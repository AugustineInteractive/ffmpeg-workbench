"""gui/pages/social/auto_subs/parts.py - two parts of the Auto-Subtitles page.

ModelPicker: the speech model - which one, whether it's downloaded, downloading
it.  WordStyle: how animated word captions look (shown for that format only)."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import ass, tasks, ui, whisper
from core.i18n import Labels, t
from core.ops import word_captions as wc
from gui.kit import dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.var import BooleanVar, IntVar, StringVar
from gui.kit.widgets import ColourBox

WORD_STYLES = Labels(
    "auto_subs.word_styles",
    {
        "highlight": "Highlight the word being said",
        "pop": "Words pop in as they're said",
        "karaoke": "Karaoke colour sweep",
        "single": "One big word at a time",
    },
)
WORD_POSITIONS = Labels(
    "auto_subs.word_positions", {"bottom": "Bottom", "middle": "Middle", "top": "Top"}
)
READY = "   ✓"


class ModelPicker(QObject):
    """The speech model (see the module's docstring); *say* tells the log when
    one is ready."""

    page_part = True
    changed = Signal()

    def __init__(self, say: Callable[[str], object]) -> None:
        super().__init__()
        self._say = say
        self.downloading = False
        self.model_var = StringVar()
        self._labels: list[str] = []
        self._status = ""
        self._button = t("btn.download")
        self.model_var.trace_add("write", lambda *_: self._show_status())

    def _g_labels(self) -> list[str]:
        return self._labels

    def _g_status(self) -> str:
        return self._status

    def _g_button(self) -> str:
        return self._button

    def _g_can(self) -> bool:
        key = self.model_key() or whisper.DEFAULT_MODEL
        return not self.downloading and not whisper.is_installed(key)

    def _g_var(self) -> QObject:
        return self.model_var

    labels = Property("QVariantList", _g_labels, notify=changed)  # type: ignore[assignment]
    status = Property(str, _g_status, notify=changed)  # type: ignore[assignment]
    buttonText = Property(str, _g_button, notify=changed)  # type: ignore[assignment]
    canDownload = Property(bool, _g_can, notify=changed)  # type: ignore[assignment]
    modelVar = Property(QObject, _g_var, constant=True)  # type: ignore[assignment]

    def fill(self, keep: str | None = None) -> None:
        self._labels = [
            whisper.MODEL_LABELS[m.key] + (READY if whisper.is_installed(m.key) else "")
            for m in whisper.MODELS.values()
        ]
        key = keep or self.model_key() or whisper.DEFAULT_MODEL
        self.changed.emit()
        self.model_var.set(self._labels[list(whisper.MODELS).index(key)])
        self._show_status()

    def model_key(self) -> str | None:
        label = self.model_var.get().replace(READY, "")
        return whisper.MODEL_LABELS.code_of(label) or None

    def _show_status(self) -> None:
        key = self.model_key() or whisper.DEFAULT_MODEL
        if whisper.is_installed(key):
            self._status = t("auto_subs.downloaded_ready_to_use_offline")
        else:
            size_mb = whisper.MODELS[key].size_mb
            self._status = t("auto_subs.not_downloaded_yet_size_mb_mb_once", size_mb=size_mb)
        self.changed.emit()

    def _set_button(self, text: str) -> None:
        self._button = text
        self.changed.emit()

    @Slot()
    def download(self) -> None:
        key = self.model_key() or whisper.DEFAULT_MODEL
        if self.downloading:
            return
        self.downloading = True
        self._set_button(t("auto_subs.downloading_0"))

        def progress(f: float) -> None:
            ui.call_soon(self._set_button, t("auto_subs.downloading_f_0f", f=f * 100))

        def done(_path: str) -> None:
            self.downloading = False
            self._set_button(t("btn.download"))
            self.fill(key)
            self._say(t("auto_subs.model_ready_label", label=whisper.MODEL_LABELS[key]))

        def failed(exc: BaseException) -> None:
            self.downloading = False
            self._set_button(t("btn.download"))
            dialogs.showerror(
                t("common.error"), t("auto_subs.could_not_download_the_model_exc", exc=exc)
            )

        tasks.submit(
            partial(whisper.download_model, key, progress),
            on_done=done,
            on_error=failed,
            name="WhisperModelDownload",
        )


class WordStyle(QObject):
    """How the animated word captions look - style, font and size, colours,
    position, words per caption, capitals and the encoder."""

    page_part = True

    def __init__(self) -> None:
        super().__init__()
        self.word_style_var = StringVar(WORD_STYLES["highlight"])
        self.word_font_var = StringVar("Montserrat")
        self.word_size_var = IntVar(72)
        self.word_colour = ColourBox("#FFFFFF")
        self.word_highlight = ColourBox("#FFE033")
        self.word_pos_var = StringVar(WORD_POSITIONS["bottom"])
        self.word_count_var = IntVar(3)
        self.word_caps_var = BooleanVar(True)
        self.word_encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9"))

    def _g_vars(self) -> dict[str, QObject]:
        return {name: var for name, var in vars(self).items() if name.endswith("_var")}

    def _g_parts(self) -> dict[str, QObject]:
        return {
            "colour": self.word_colour,
            "highlight": self.word_highlight,
            "encoder": self.word_encoder,
        }

    def _g_choices(self) -> dict[str, list[str]]:
        return {
            "styles": list(WORD_STYLES.values()),
            "fonts": ass.families(),
            "positions": list(WORD_POSITIONS.values()),
        }

    styleVars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    styleParts = Property("QVariantMap", _g_parts, constant=True)  # type: ignore[assignment]
    choices = Property("QVariantMap", _g_choices, constant=True)  # type: ignore[assignment]

    def caption_style(self) -> wc.CaptionStyle:
        return wc.CaptionStyle(
            style=WORD_STYLES.code_of(self.word_style_var.get(), "highlight"),
            font=self.word_font_var.get() or "Montserrat",
            size=int(self.word_size_var.get()),
            colour=self.word_colour.colour,
            highlight=self.word_highlight.colour,
            position=WORD_POSITIONS.code_of(self.word_pos_var.get(), "bottom"),
            words=int(self.word_count_var.get()),
            caps=bool(self.word_caps_var.get()),
        )
