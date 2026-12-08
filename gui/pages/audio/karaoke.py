"""gui/pages/audio/karaoke.py - Karaoke Generator (the engine is core/ops/karaoke.py)

Turns any music video into a singalong karaoke track in three steps:
  1. Whisper transcribes every word with precise timing.
  2. An ASS subtitle file with fill-karaoke tags colours each word left to right
     as it is sung - standard karaoke machine behaviour.
  3. FFmpeg renders the final video: centre-channel vocal cancellation, the
     picture darkened for legibility, the karaoke lines burnt in.
"""

from __future__ import annotations

import os
from functools import partial

from PySide6.QtCore import Property, Slot

from core import tasks
from core.i18n import Choices, t
from core.ops import karaoke as ko
from core.tools import ToolId
from gui.bridge import tidy
from gui.kit import common, dialogs
from gui.kit.note import Note
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import BooleanVar, DoubleVar, StringVar
from gui.kit.widgets import pick_other

MODELS = Choices(
    "karaoke.models",
    {  # label: core.whisper model key (whisper.cpp, downloaded once on first use)
        "Tiny - fastest, rough (32 MB)": "tiny",
        "Base - fast (60 MB)": "base",
        "Small - good balance (190 MB)": "small",
        "Large v3 Turbo - most accurate (574 MB)": "turbo",
    },
)

LANG_CODES = Choices(
    "karaoke.lang_codes",
    {
        "auto-detect": None,
        "English": "en",
        "Spanish": "es",
        "French": "fr",
        "German": "de",
        "Italian": "it",
        "Portuguese": "pt",
        "Dutch": "nl",
        "Russian": "ru",
        "Chinese": "zh",
        "Japanese": "ja",
        "Korean": "ko",
        "Arabic": "ar",
        "Hindi": "hi",
        "Turkish": "tr",
        "Polish": "pl",
    },
)


def _whisper_ok() -> bool:
    """The bundled whisper.cpp engine is present (models download on demand)."""
    from core import whisper

    return bool(whisper.cli_path())


def _swatch(ass: str) -> str:
    """'&H00BBGGRR' -> '#RRGGBB' (to show the colour beside its name)."""
    bgr = ass[-6:]
    return f"#{bgr[4:6]}{bgr[2:4]}{bgr[0:2]}"


class KaraokePage(Page):
    TOOL = ToolId.KARAOKE_GENERATOR

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._src_var = StringVar()
        self.src_row = FileBox(self._src_var, on_change=self._source_chosen)
        self._model_var = StringVar(list(MODELS.keys())[2])
        self._model_var.trace_add("write", lambda *_: self._check_whisper())
        self._lang_var = StringVar(LANG_CODES.label("auto-detect"))
        self._darkness = DoubleVar(0.28)
        self._font_size = StringVar("72")
        self._col_unsung = StringVar("Yellow")
        self._col_sung = StringVar("Green")
        self._rm_vocals = BooleanVar(True)
        self._two_lines = BooleanVar(False)
        self._out_var = StringVar()
        self.out_row = SaveBox(
            self._out_var, suggest=lambda: self.suggest_output(self.src_row.path, "karaoke")
        )
        self.whisper_note = Note(t("karaoke.checking_for_whisper"))
        self.after(120, self._check_whisper)
        self.main_action = self._generate

    # what the QML shows ────────────────────────────────────────────────────
    def _g_models(self) -> list[str]:
        return list(MODELS.keys())

    def _g_langs(self) -> list[str]:
        return list(LANG_CODES)

    def _g_colours(self) -> list[dict[str, str]]:
        return [{"value": k, "text": k, "swatch": _swatch(v)} for k, v in ko.ASS_COLOURS.items()]

    modelChoices = Property("QVariantList", _g_models, constant=True)  # type: ignore[assignment]
    langChoices = Property("QVariantList", _g_langs, constant=True)  # type: ignore[assignment]
    colourChoices = Property("QVariantList", _g_colours, constant=True)  # type: ignore[assignment]

    @Slot(str, result=str)
    def swatch(self, name: str) -> str:
        return _swatch(ko.ASS_COLOURS.get(name, ko.ASS_COLOURS["White"]))

    @Slot()
    def surprise(self) -> None:
        """🎲 Surprise me: a random pair of colours for the words still to sing and sung."""
        colours = list(ko.ASS_COLOURS)
        self._col_unsung.set(pick_other(colours, self._col_unsung.get()))
        self._col_sung.set(pick_other([c for c in colours if c != self._col_unsung.get()]))

    # ── the speech engine ───────────────────────────────────────────────────
    def _check_whisper(self) -> None:
        from core import whisper

        key = MODELS.get(self._model_var.get(), "base")
        if not whisper.cli_path():
            self.whisper_note.set(
                tidy(t("karaoke.the_speech_engine_whisper_cli_is_missing")), "bad"
            )
        elif whisper.is_installed(key):
            self.whisper_note.set(tidy(t("karaoke.speech_recognition_ready_runs_offline")), "ok")
        else:
            label = whisper.MODEL_LABELS[key]
            self.whisper_note.set(
                tidy(t("karaoke.the_label_model_downloads_once_on_first", label=label))
            )

    def _model_ready(self, _path: str) -> None:
        self.log_line("✅  Model ready.")
        self.whisper_note.set_busy(False)
        self._check_whisper()

    def _model_failed(self, exc: BaseException) -> None:
        self.whisper_note.set_busy(False)
        self.log_line(f"❌  Download failed: {exc}")

    @Slot()
    def installWhisper(self) -> None:
        from core import whisper

        key = MODELS.get(self._model_var.get(), "base")
        self.log_line(f"Downloading {whisper.MODEL_LABELS[key]}…")
        self.whisper_note.set_busy(True)
        tasks.submit(
            partial(whisper.download_model, key),
            on_done=self._model_ready,
            on_error=self._model_failed,
            name="KaraokeModel",
        )

    def _source_chosen(self, path: str) -> None:
        if not self._out_var.get():
            self._out_var.set(os.path.splitext(path)[0] + "_karaoke.mp4")

    # ── generate ────────────────────────────────────────────────────────────
    def _settings(self) -> ko.Karaoke | None:
        try:
            return ko.Karaoke(
                model=MODELS.get(self._model_var.get(), "base"),
                language=LANG_CODES.get(self._lang_var.get()) or "auto",
                darkness=float(self._darkness.get()),
                font_size=max(12, int(self._font_size.get())),
                sung=ko.ASS_COLOURS.get(self._col_sung.get(), ko.ASS_COLOURS["Green"]),
                waiting=ko.ASS_COLOURS.get(self._col_unsung.get(), ko.ASS_COLOURS["Yellow"]),
                remove_vocals=self._rm_vocals.get(),
                two_lines=self._two_lines.get(),
            )
        except ValueError:
            dialogs.showerror(t("msg.bad_input_title"), t("msg.font_size_whole_number"))
            return None

    def _generate(self) -> None:
        src = self._src_var.get().strip()
        out = self._out_var.get().strip()
        if not src or not os.path.exists(src):
            dialogs.showwarning(t("common.warning"), t("karaoke.no_source_message"))
            return
        if not _whisper_ok():
            dialogs.showerror(
                t("karaoke.whisper_not_installed_title"), t("karaoke.install_first_message")
            )
            return
        out = self.confirm_output(out or self.suggest_output(src, "karaoke"), [src])
        if not out:
            return
        self._out_var.set(out)
        settings = self._settings()
        if settings is None:
            return
        self.log.clear()
        common.queue_job(
            self,
            common.Job(
                name="Karaoke",
                out=out,
                work=partial(ko.make_karaoke, src, out, settings),
                inputs=[src],
            ),
        )
