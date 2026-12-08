"""gui/pages/social/auto_subs/page.py - Auto-Subtitles

Speech to subtitles with whisper.cpp (bundled, runs fully offline once a
model has been downloaded).  Choose a model size, language (or automatic
detection) and line length; optionally translate to English.  The result is
an .srt / .vtt file next to the video, which can then be burned in with the
Hard-Subber, added as a soft subtitle track, or edited in the Subtitle Editor.
The job itself is core/ops/auto_subs.py.
"""

from __future__ import annotations

import os
from functools import partial

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core import whisper
from core.i18n import Labels, t, t_or
from core.ops import subtitles as subs_ops
from core.ops.auto_subs import (
    FORMAT_EXTS,
    Options,
    Transcription,
    WordCaptions,
    iso639_2,
    whisper_formats,
)
from core.queue_manager import Hooks
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.time_fields import Span
from gui.kit.var import BooleanVar, IntVar, StringVar
from gui.pages.social.auto_subs.parts import ModelPicker, WordStyle

FORMATS = Labels(
    "auto_subs.formats",
    {
        "srt": "SubRip (.srt) - works everywhere",
        "vtt": "WebVTT (.vtt) - web players",
        "both": "Both .srt and .vtt",
        "txt": "Plain transcript (.txt)",
        "words": "Animated word captions - burned into the video (TikTok style)",
    },
)
NO_AUDIO = "(no audio)"


class AutoSubsPage(Page):
    TOOL = ToolId.AUTO_SUBTITLES
    tracksChanged = Signal()
    madeChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self._info: ff.MediaInfo | None = None
        self._last_subs: str | None = None
        self._last_lang = ""
        self._tracks: list[str] = []
        self.src_row = FileBox(self.src_var, kind="media", on_change=self._source_changed)
        self.models = ModelPicker(say=lambda m: self.log_line(m, "success"))
        self.lang_var = StringVar(whisper.LANGUAGE_LABELS["auto"])
        self.translate_var = BooleanVar(False)
        self.maxlen_var = IntVar(42)
        self.prompt_var = StringVar()
        self.track_var = StringVar()
        self.part = Span(start="", source=lambda: self.src_row.path)  # its hint: under it
        self.fmt_var = StringVar(FORMATS["srt"])
        self.words = WordStyle()
        self.out_row = SaveBox(kind="subtitle", ext=".srt", suggest=self._suggest)
        self.fmt_var.trace_add("write", lambda *_: self._fmt_changed())
        self.models.fill()
        if not whisper.cli_path():
            self.log_line(t("auto_subs.the_whisper_cli_engine_is_missing_from"), "error")
        self.main_action = self._run

    # what the QML shows ────────────────────────────────────────────────────
    def _g_langs(self) -> list[str]:
        return list(whisper.LANGUAGE_LABELS.values())

    def _g_formats(self) -> list[str]:
        return list(FORMATS.values())

    def _g_tracks(self) -> list[str]:
        return self._tracks

    def _g_made(self) -> bool:
        subs = self._last_subs
        return bool(subs) and str(subs).endswith((".srt", ".vtt"))

    def _g_words(self) -> bool:
        return self._fmt() == "words"

    languageChoices = Property("QVariantList", _g_langs, constant=True)  # type: ignore[assignment]
    formatChoices = Property("QVariantList", _g_formats, constant=True)  # type: ignore[assignment]
    trackChoices = Property("QVariantList", _g_tracks, notify=tracksChanged)  # type: ignore[assignment]
    made = Property(bool, _g_made, notify=madeChanged)  # type: ignore[assignment]
    wordsChosen = Property(bool, _g_words, notify=madeChanged)  # type: ignore[assignment]

    def _fmt_changed(self) -> None:
        self.out_row.set(self._suggest())
        self.madeChanged.emit()

    # ── source ───────────────────────────────────────────────────────────────
    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        tracks: list[str] = []
        if self._info is not None:
            for i, a in enumerate(self._info.audio_streams):
                desc = f"Track {i + 1}: {a.codec}, {a.channels} ch"
                if a.language:
                    desc += f" [{a.language}]"
                if a.title:
                    desc += f" {a.title}"
                tracks.append(desc)
        self._tracks = tracks or [NO_AUDIO]
        self.tracksChanged.emit()
        self.track_var.set(self._tracks[0])
        self.out_row.set(self._suggest())
        self._last_subs = None
        self.madeChanged.emit()

    def _fmt(self) -> str:
        return FORMATS.code_of(self.fmt_var.get(), "srt")

    def _suggest(self) -> str:
        src = self.src_row.path
        if not src:
            return ""
        if self._fmt() == "words":
            return self.suggest_output(src, "captions", ".mp4")
        ext = {"vtt": ".vtt", "txt": ".txt"}.get(self._fmt(), ".srt")
        return os.path.splitext(src)[0] + ext

    # ── generate ─────────────────────────────────────────────────────────────
    def _transcribable(self, src: str) -> ff.MediaInfo | None:
        """*src*'s details when it has sound and the speech engine is here (else says why)."""
        info = common.check_source(self, src, need_video=False)
        if info is None:
            return None
        if not info.has_audio:
            dialogs.showwarning(t("common.warning"), t("auto_subs.this_file_has_no_audio_track_to"))
            return None
        if not whisper.cli_path():
            dialogs.showerror(
                t("common.error"), t("auto_subs.the_speech_to_text_engine_whisper_cli")
            )
            return None
        return info

    def _options(self, info: ff.MediaInfo) -> Options | None:
        """What whisper is asked for (None, said why, when the part can't be used)."""
        try:
            start, end = self.part.span(info.duration)
            if info.duration and start >= info.duration:
                raise ValueError(t("auto_subs.part_starts_after_the_end"))
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return None
        return Options(
            whisper.LANGUAGE_LABELS.code_of(self.lang_var.get(), "auto"),
            self.translate_var.get(),
            int(self.maxlen_var.get()),
            self.prompt_var.get(),
            start,
            end,
        )

    def _job(self, src: str, info: ff.MediaInfo, opts: Options) -> Transcription | None:
        fmt = self._fmt()
        if fmt == "words" and not info.has_video:
            dialogs.showwarning(
                t("common.warning"),
                t_or("auto_subs.words_need_a_video", "Animated captions need a video."),
            )
            return None
        outputs = self._outputs(src, fmt)
        if outputs is None:
            return None
        key = self.models.model_key() or whisper.DEFAULT_MODEL
        stream = (
            self._tracks.index(self.track_var.get()) if self.track_var.get() in self._tracks else 0
        )
        duration = info.duration or None
        formats = whisper_formats(fmt)
        if fmt != "words":
            return Transcription(src, key, stream, duration, formats, outputs, opts)
        venc = self.words.word_encoder.video_encode(common.container_of(outputs[0]))
        return WordCaptions(
            src,
            key,
            stream,
            duration,
            formats,
            outputs,
            opts,
            share=0.6,
            style=self.words.caption_style(),
            venc=venc,
            info=info,
        )

    def _run(self) -> None:
        src = self.src_row.path
        info = self._transcribable(src)
        if info is None:
            return
        opts = self._options(info)
        job = self._job(src, info, opts) if opts is not None else None
        if job is None:
            return
        key = job.model
        common.queue_job(
            self,
            common.Job(
                name="Auto-Subtitles",
                out=job.outputs[0],
                work=job.run,
                duration=job.duration,
                inputs=[src],
            ),
            hooks=Hooks(on_complete=partial(self._transcribed, job, key)),
        )
        self.log_line(
            t(
                "auto_subs.transcribing_with_label_value",
                label=whisper.MODEL_LABELS[key],
                value="auto language" if job.opts.language == "auto" else job.opts.language,
            )
        )

    def _outputs(self, src: str, fmt: str) -> list[str] | None:
        """The subtitle files to write (two for SRT + VTT); None if the person backs out."""
        exts = FORMAT_EXTS[fmt]
        base = os.path.splitext(self.out_row.path or self._suggest())[0]
        first = self.confirm_output(base + exts[0], [src], default_ext=exts[0])
        if not first:
            return None
        base = os.path.splitext(first)[0]
        outputs = [base + e for e in exts]
        self.out_row.set(outputs[0])
        return outputs

    def _transcribed(self, job: Transcription, key: str, _tid: str, rc: int) -> None:
        """On success, the follow-up buttons light up."""
        self.models.fill(key)
        if rc == 0:
            self._last_subs = job.outputs[0]
            self._last_lang = "en" if job.opts.translate else job.detected
            self.log_line("Saved: " + ", ".join(job.outputs), "success")
        self.madeChanged.emit()

    # ── follow-ups ───────────────────────────────────────────────────────────
    @Slot()
    def burn(self) -> None:
        self._hand_over(ToolId.HARD_SUBBER)

    @Slot()
    def edit(self) -> None:
        self._hand_over(ToolId.SUBTITLE_EDITOR)

    def _hand_over(self, tool: ToolId) -> None:
        """The subtitles just made, and their video, to the Hard-Subber or the Subtitle Editor."""
        subs, src = self._last_subs, self.src_row.path
        if not subs or not os.path.isfile(subs):
            return
        page = self.goto_tool(tool)
        take = getattr(page, "take_subtitles", None)
        if callable(take):
            take(src, subs)

    @Slot()
    def mux(self) -> None:
        subs, src = self._last_subs, self.src_row.path
        info = common.check_source(self, src)
        if info is None or not subs:
            return
        container = common.container_of(src)
        ext = os.path.splitext(src)[1] if container in subs_ops.SOFT_SUB_CODEC else ".mkv"
        out = self.confirm_output(
            self.suggest_output(src, "subtitled", ext), [src, subs], default_ext=ext
        )
        if not out:
            return
        n = len([st for st in info.streams if st.type == "subtitle"])  # new track goes after these
        cmd = subs_ops.add_track_cmd(src, subs, out, iso639_2(self._last_lang or ""), after=n)
        self.run_ffmpeg(
            cmd,
            on_done=lambda rc: self.show_result(rc, out),
            duration=info.duration or None,
            output=out,
            inputs=[src, subs],
            name="Add subtitle track",
        )
