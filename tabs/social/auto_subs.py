"""
tabs/social/auto_subs.py  -  Auto-Subtitles

Speech to subtitles with whisper.cpp (bundled, runs fully offline once a
model has been downloaded).  Choose a model size, language (or automatic
detection) and line length; optionally translate to English.  The result is
an .srt / .vtt file next to the video, which can then be burned in with the
Hard-Subber or added as a soft subtitle track.
"""

from __future__ import annotations

import os
import re
import shutil
import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from tkinter import messagebox, ttk

from core import ass, tasks, whisper
from core import ffmpeg as ff
from core.encoders import VideoEncode
from core.i18n import Labels, t, t_or
from core.ops import subtitles as subs_ops
from core.ops import word_captions as wc
from core.queue_manager import Hooks, TaskContext
from core.scaling import px
from core.tools import ToolId
from tabs import common
from tabs.base_tab import CLR, UI_FONT, BaseTab, form_row
from tabs.kit.contracts import TakesSubtitles
from tabs.kit.reorder import keep_order
from tabs.kit.time_fields import RangePicker
from tabs.widgets import FileRow, SaveRow, output_box, scroll_body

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


@dataclass(frozen=True)
class _Options:
    language: str  # "auto" or a code
    translate: bool
    max_len: int
    prompt: str
    start: float = 0.0  # only from here...
    end: float | None = None  # ...to here (None: the end)


@dataclass
class _Transcription:
    """Speech to subtitles: the model (downloaded once), the sound as 16 kHz
    WAV, whisper-cli, then the files copied to their places."""

    src: str
    model: str
    stream: int
    duration: float | None
    formats: tuple[str, ...]
    outputs: list[str]
    opts: _Options
    detected: str = ""
    share: float = 1.0  # how much of the progress bar the speech recognition fills

    def __post_init__(self) -> None:
        self.detected = self.opts.language if self.opts.language != "auto" else ""

    def run(self, _p: object, cancelled: Callable[[], bool], ctx: TaskContext) -> int:
        out_base = self.transcribe(ctx, cancelled)
        for fmt_, final in zip(self.formats, self.outputs, strict=False):
            produced = f"{out_base}.{fmt_}"
            if not os.path.isfile(produced) or os.path.getsize(produced) == 0:
                raise RuntimeError("No speech was recognised in this file.")
            shutil.copyfile(produced, ctx.output(final))
        return 0

    def transcribe(self, ctx: TaskContext, cancelled: Callable[[], bool]) -> str:
        """Run whisper; returns the base path its files (base.srt, base.json...) are at."""
        if not whisper.is_installed(self.model):
            ctx.log(
                t(
                    "auto_subs.downloading_the_label_model_one_time",
                    label=whisper.MODEL_LABELS[self.model],
                )
            )
            whisper.download_model(self.model, lambda f: ctx.progress(0.25 * f), cancelled)
        tmp = ctx.tempdir()
        wav = os.path.join(tmp, "audio.wav")
        o = self.opts
        ctx.span(0.25, 0.3).run(  # up to the end of the part: whisper skips to its start
            whisper.audio_extract_cmd(self.src, wav, duration=o.end, stream=self.stream),
            duration=o.end or self.duration,
        )
        out_base = os.path.join(tmp, "subs")
        cmd = whisper.transcribe_cmd(
            wav,
            whisper.model_path(self.model),
            out_base,
            language=o.language,
            translate=o.translate,
            max_len=o.max_len,
            formats=self.formats,
            prompt=o.prompt,
        )
        cmd += whisper.offset_args(o.start)
        ctx.log("$ " + ff.format_cmd(cmd))
        res = ff.run(cmd, on_line=partial(self._line, ctx), cancel=cancelled)
        if res.cancelled:
            raise ff.CancelledError("cancelled")
        if res.returncode != 0:
            ctx.task.log_tail = res.log_tail[-40:]
            raise RuntimeError("Speech recognition failed:\n" + "\n".join(res.log_tail[-6:]))
        return out_base

    def _line(self, ctx: TaskContext, line: str) -> None:
        m = re.search(r"auto-detected language:\s*([a-z]{2,3})", line)
        if m:
            self.detected = m.group(1)
        frac = whisper.parse_progress(line)
        if frac is not None:
            ctx.progress(0.3 + (self.share - 0.3) * frac)
        elif line.startswith("[") or "auto-detected language" in line:
            ctx.log(line)


@dataclass
class _WordCaptions(_Transcription):
    """Speech to animated word captions burned into the video: whisper's word
    times (JSON), an ASS script in the chosen style (kept next to the video,
    to edit or reuse), then one encode."""

    style: wc.CaptionStyle = field(default_factory=wc.CaptionStyle)
    venc: VideoEncode | None = None
    info: ff.MediaInfo | None = None

    def run(self, _p: object, cancelled: Callable[[], bool], ctx: TaskContext) -> int:
        from core.ops.karaoke import segments_from_whispercpp
        from core.ops.shared import RenderJob

        base = self.transcribe(ctx, cancelled)
        if not os.path.isfile(base + ".json"):
            raise RuntimeError("No speech was recognised in this file.")
        lines = segments_from_whispercpp(base + ".json")
        if not lines:
            raise RuntimeError("No speech was recognised in this file.")
        assert self.info is not None and self.venc is not None
        final = self.outputs[0]
        script = wc.script(lines, common.even_size(self.info), self.style)
        ass_path = script.write(os.path.splitext(final)[0] + ".ass")
        ctx.log(t_or("auto_subs.captions_file", "Captions: {path}").format(path=ass_path))
        job = RenderJob(
            src=self.src,
            info=self.info,
            out=ctx.output(final),
            chain=ass.subtitles_filter(ass_path),
            name="Word captions",
        )
        ctx.span(0.6, 1.0).run(job.command(self.venc), duration=self.duration)
        return 0


class WordStyle:
    """How the animated word captions look - style, font and size, colours,
    position, words per caption, capitals and the encoder (shown for that format only)."""

    def __init__(self, anchor: tk.Frame) -> None:

        box = self.box = tk.LabelFrame(
            anchor, text=f"  {t_or('auto_subs.caption_style', 'Caption style')}  ", padx=px(10)
        )
        self.word_style_var = tk.StringVar(value=WORD_STYLES["highlight"])
        form_row(
            box,
            0,
            t_or("auto_subs.style", "Style:"),
            ttk.Combobox(
                box,
                textvariable=self.word_style_var,
                values=list(WORD_STYLES.values()),
                state="readonly",
                width=32,
            ),
            label_width=16,
        )
        self.word_font_var = tk.StringVar(value="Montserrat")
        self.word_size_var = tk.IntVar(value=72)
        form_row(
            box,
            1,
            t_or("auto_subs.font", "Font:"),
            ttk.Combobox(
                box,
                textvariable=self.word_font_var,
                values=ass.families(),
                state="readonly",
                width=20,
            ),
            tk.Scale(
                box,
                variable=self.word_size_var,
                from_=32,
                to=140,
                orient="horizontal",
                length=px(160),
            ),
            label_width=16,
        )
        self._build_word_look(box)

    def _build_word_look(self, box: tk.LabelFrame) -> None:
        """Colours, position, words per caption, capitals and the encoder."""
        from tabs.kit.widgets import ColourButton
        from tabs.widgets import EncoderPanel

        self.word_colour = ColourButton(box, "#FFFFFF", show_hex=True, width=9)
        self.word_highlight = ColourButton(box, "#FFE033", show_hex=True, width=9)
        form_row(
            box,
            2,
            t_or("auto_subs.colours", "Colours:"),
            self.word_colour,
            self.word_highlight,
            tk.Label(
                box,
                text=t_or("auto_subs.text_and_highlight", "text, highlight"),
                fg=CLR["fgdim"],
                font=(UI_FONT, 8),
            ),
            label_width=16,
        )
        self.word_pos_var = tk.StringVar(value=WORD_POSITIONS["bottom"])
        self.word_count_var = tk.IntVar(value=3)
        self.word_caps_var = tk.BooleanVar(value=True)
        form_row(
            box,
            3,
            t_or("auto_subs.position", "Position:"),
            ttk.Combobox(
                box,
                textvariable=self.word_pos_var,
                values=list(WORD_POSITIONS.values()),
                state="readonly",
                width=10,
            ),
            tk.Label(box, text=t_or("auto_subs.words_per_caption", "Words per caption:")),
            tk.Scale(
                box, variable=self.word_count_var, from_=1, to=6, orient="horizontal", length=px(90)
            ),
            tk.Checkbutton(
                box, text=t_or("auto_subs.all_caps", "ALL CAPS"), variable=self.word_caps_var
            ),
            label_width=16,
        )
        self.word_encoder = EncoderPanel(box, codecs=("h264", "hevc", "av1", "vp9"))
        self.word_encoder.grid(row=4, column=0, columnspan=5, sticky="w", pady=px(4))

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


class ModelPicker:
    """The speech model: which one, whether it's downloaded, and downloading it
    (*say* tells the log when one is ready)."""

    def __init__(self, box: tk.LabelFrame, page: BaseTab, say: Callable[[str], object]) -> None:
        self._page = page
        self._say = say
        self.downloading = False
        self.model_var = tk.StringVar()
        self.model_box = ttk.Combobox(box, textvariable=self.model_var, state="readonly", width=40)
        self.model_box.bind("<<ComboboxSelected>>", lambda _e: self._status())
        self.dl_btn = tk.Button(
            box, text=t("btn.download"), relief="flat", cursor="hand2", command=self.download
        )
        form_row(box, 0, t("common.model"), self.model_box, self.dl_btn, label_width=18)
        self.model_lbl = tk.Label(box, text="", fg=CLR["fgdim"], font=(UI_FONT, 8))
        self.model_lbl.grid(row=1, column=1, columnspan=3, sticky="w")

    def fill(self, keep: str | None = None) -> None:
        labels: list[str] = []
        for m in whisper.MODELS.values():
            labels.append(
                whisper.MODEL_LABELS[m.key] + ("   ✓" if whisper.is_installed(m.key) else "")
            )
        self.model_box.config(values=labels)
        key = keep or self.model_key() or whisper.DEFAULT_MODEL
        self.model_var.set(labels[list(whisper.MODELS).index(key)])
        self._status()

    def model_key(self) -> str | None:
        label = self.model_var.get().replace("   ✓", "")
        return whisper.MODEL_LABELS.code_of(label) or None

    def _status(self) -> None:
        key = self.model_key() or whisper.DEFAULT_MODEL
        if whisper.is_installed(key):
            self.model_lbl.config(text=t("auto_subs.downloaded_ready_to_use_offline"))
            self.dl_btn.config(state="disabled")
        else:
            m = whisper.MODELS[key]
            self.model_lbl.config(
                text=t("auto_subs.not_downloaded_yet_size_mb_mb_once", size_mb=m.size_mb)
            )
            self.dl_btn.config(state="normal" if not self.downloading else "disabled")

    def download(self, then: Callable[[], object] | None = None) -> None:
        key = self.model_key() or whisper.DEFAULT_MODEL
        if self.downloading:
            return
        self.downloading = True
        self.dl_btn.config(state="disabled", text=t("auto_subs.downloading_0"))

        def progress(f: float) -> None:
            self._page.call_ui(
                lambda: self.dl_btn.config(text=t("auto_subs.downloading_f_0f", f=f * 100))
            )

        def done(_path: str) -> None:
            self.downloading = False
            self.dl_btn.config(text=t("btn.download"))
            self.fill(key)
            self._say(t("auto_subs.model_ready_label", label=whisper.MODEL_LABELS[key]))
            if then is not None:
                then()

        def failed(exc: BaseException) -> None:
            self.downloading = False
            self.dl_btn.config(text=t("btn.download"), state="normal")
            messagebox.showerror(
                t("common.error"),
                t("auto_subs.could_not_download_the_model_exc", exc=exc),
                parent=self._page,
            )

        tasks.submit(
            partial(whisper.download_model, key, progress),
            on_done=done,
            on_error=failed,
            name="WhisperModelDownload",
        )


class AutoSubsTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.src_var = tk.StringVar()
        self._info: ff.MediaInfo | None = None
        self._last_subs = None
        self._last_lang = ""
        self._build_ui()

    def _build_ui(self) -> None:
        body, eng = self._build_header()
        self._build_output(body, eng)

    def _build_header(self) -> tuple[tk.Frame, tk.LabelFrame]:
        self.make_header(
            self,
            t("tab.auto_subtitles"),
            t("auto_subs.turn_speech_into_subtitles_with_whisper_runs"),
            icon="🗣",
        )
        body = scroll_body(self)
        self.src_row = FileRow(
            body,
            t("common.source_video"),
            self.src_var,
            kind="media",
            on_change=self._source_changed,
        )
        self.src_row.pack(fill="x", padx=px(20), pady=px(10, 4))

        eng = tk.LabelFrame(body, text=t("auto_subs.speech_recognition"), padx=px(12), pady=px(8))
        eng.pack(fill="x", padx=px(20), pady=px(6))

        self.models = ModelPicker(
            eng, self, say=lambda m: self.log_tagged(self.console, m, "success")
        )
        self.lang_var = tk.StringVar(value=whisper.LANGUAGE_LABELS["auto"])
        self.form_row(
            eng,
            2,
            t("auto_subs.spoken_language"),
            ttk.Combobox(
                eng,
                textvariable=self.lang_var,
                state="readonly",
                values=list(whisper.LANGUAGE_LABELS.values()),
                width=24,
            ),
            label_width=18,
        )
        self.translate_var = tk.BooleanVar(value=False)
        self.form_row(
            eng,
            3,
            "",
            tk.Checkbutton(
                eng,
                text=t("auto_subs.translate_the_subtitles_into_english"),
                variable=self.translate_var,
            ),
            label_width=18,
        )
        self.maxlen_var = tk.IntVar(value=42)
        self.form_row(
            eng,
            4,
            t("auto_subs.max_characters_line"),
            tk.Scale(
                eng, variable=self.maxlen_var, from_=0, to=80, orient="horizontal", length=px(200)
            ),
            tk.Label(
                eng,
                text=t("auto_subs.0_whole_sentences_32_42_suits_most"),
                fg=CLR["fgdim"],
                font=(UI_FONT, 8),
            ),
            label_width=18,
        )
        return body, eng

    def _build_output(self, body: tk.Frame, eng: tk.LabelFrame) -> None:
        self.prompt_var = tk.StringVar()
        self.form_row(
            eng,
            5,
            t("auto_subs.names_terms"),
            tk.Entry(eng, textvariable=self.prompt_var, width=44),
            tk.Label(
                eng, text=t("auto_subs.optional_helps_spelling"), fg=CLR["fgdim"], font=(UI_FONT, 8)
            ),
            label_width=18,
        )
        self.track_var = tk.StringVar()
        self.track_box = ttk.Combobox(eng, textvariable=self.track_var, state="readonly", width=40)
        keep_order(self.track_box)  # a file's tracks, read by position
        self.form_row(eng, 6, t("loudness.audio_track"), self.track_box, label_width=18)
        self.part = RangePicker(
            eng,
            start="",
            end_hint=t("auto_subs.only_part_hint"),
            source=lambda: self.src_row.path,
        )
        self.form_row(eng, 7, t("auto_subs.only_part"), self.part, label_width=18)

        out = output_box(body)
        self.fmt_var = tk.StringVar(value=FORMATS["srt"])
        fr = tk.Frame(out)
        fr.pack(fill="x")
        tk.Label(fr, text=t("common.format"), width=10, anchor="w").pack(side="left")
        fmt_box = ttk.Combobox(
            fr, textvariable=self.fmt_var, values=list(FORMATS.values()), state="readonly", width=52
        )
        fmt_box.pack(side="left")
        fmt_box.bind("<<ComboboxSelected>>", lambda _e: self._fmt_changed())
        self._words_anchor = tk.Frame(out)
        self._words_anchor.pack(fill="x")
        self.words = WordStyle(self._words_anchor)
        self.out_row = SaveRow(
            out,
            t_or("auto_subs.save_as", "Save as:"),
            kind="subtitle",
            ext=".srt",
            suggest=self._suggest,
        )
        self.out_row.pack(fill="x", pady=px(6, 0))

        self.btn_render = self.make_render_btn(
            body, t("auto_subs.generate_subtitles_2"), self._run, width=26
        )
        self.btn_render.pack(pady=px(8))
        self._build_follow_ups(body)

        self.console = self.make_console_block(body, height=8)
        self.models.fill()
        if not whisper.cli_path():
            self.log_tagged(
                self.console,
                t("auto_subs.the_whisper_cli_engine_is_missing_from"),
                "error",
            )

    def _build_follow_ups(self, body: tk.Frame) -> None:
        """What to do with the subtitles made: burn them in, add them as a track, edit them."""
        after = tk.Frame(body)
        after.pack(pady=px(0, 6))
        self.burn_btn = tk.Button(
            after,
            text=t("auto_subs.burn_into_the_video"),
            relief="flat",
            state="disabled",
            command=partial(self._hand_over, ToolId.HARD_SUBBER),
        )
        self.burn_btn.pack(side="left", padx=px(6))
        self.mux_btn = tk.Button(
            after,
            text=t("auto_subs.add_as_a_subtitle_track"),
            relief="flat",
            state="disabled",
            command=self._mux,
        )
        self.mux_btn.pack(side="left", padx=px(6))
        self.edit_btn = tk.Button(
            after,
            text=t("auto_subs.edit_subtitles"),
            relief="flat",
            state="disabled",
            command=partial(self._hand_over, ToolId.SUBTITLE_EDITOR),
        )
        self.edit_btn.pack(side="left", padx=px(6))

    def _fmt_changed(self) -> None:
        if self._fmt() == "words":
            self.words.box.pack(fill="x", pady=px(6, 0))
        else:
            self.words.box.pack_forget()
        self.out_row.set(self._suggest())

    # ── models ───────────────────────────────────────────────────────────────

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
        self.track_box.config(values=tracks or ["(no audio)"])
        self.track_var.set(tracks[0] if tracks else "(no audio)")
        self.out_row.set(self._suggest())
        self._last_subs = None
        for btn in (self.burn_btn, self.mux_btn, self.edit_btn):
            btn.config(state="disabled")

    def _fmt(self) -> str:
        return next((k for k, v in FORMATS.items() if v == self.fmt_var.get()), "srt")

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
            messagebox.showwarning(
                t("common.warning"), t("auto_subs.this_file_has_no_audio_track_to"), parent=self
            )
            return None
        if not whisper.cli_path():
            messagebox.showerror(
                t("common.error"),
                t("auto_subs.the_speech_to_text_engine_whisper_cli"),
                parent=self,
            )
            return None
        return info

    def _run(self) -> None:
        src = self.src_row.path
        info = self._transcribable(src)
        if info is None:
            return
        fmt = self._fmt()
        outputs = self._outputs(src, fmt)
        if outputs is None:
            return
        key = self.models.model_key() or whisper.DEFAULT_MODEL
        lang = whisper.LANGUAGE_LABELS.code_of(self.lang_var.get(), "auto")
        tracks = list(self.track_box.cget("values"))
        stream = tracks.index(self.track_var.get()) if self.track_var.get() in tracks else 0
        try:
            start, end = self.part.span(info.duration)
            if info.duration and start >= info.duration:
                raise ValueError(t("auto_subs.part_starts_after_the_end"))
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        opts = _Options(
            lang,
            self.translate_var.get(),
            int(self.maxlen_var.get()),
            self.prompt_var.get(),
            start,
            end,
        )
        formats = {"both": ("srt", "vtt"), "words": ("json",)}.get(fmt, (fmt,))
        duration = info.duration or None
        if fmt == "words":
            if not info.has_video:
                messagebox.showwarning(
                    t("common.warning"),
                    t_or("auto_subs.words_need_a_video", "Animated captions need a video."),
                    parent=self,
                )
                return
            container = common.container_of(outputs[0])
            job: _Transcription = _WordCaptions(
                src,
                key,
                stream,
                duration,
                formats,
                outputs,
                opts,
                share=0.6,
                style=self.words.caption_style(),
                venc=self.words.word_encoder.video_encode(container),
                info=info,
            )
        else:
            job = _Transcription(src, key, stream, duration, formats, outputs, opts)
        tid = self.enqueue_render(
            "Auto-Subtitles",
            outputs[0],
            work=job.run,
            expected_duration=duration,
            inputs=[src],
            hooks=Hooks(
                on_progress=lambda _t, line: self.log(self.console, line),
                on_complete=partial(self._transcribed, job, key),
            ),
        )
        self.btn_render.config(text=f"✖ {t('btn.cancel')}", command=lambda: self.cancel_render(tid))
        self.log(
            self.console,
            t(
                "auto_subs.transcribing_with_label_value",
                label=whisper.MODEL_LABELS[key],
                value="auto language" if lang == "auto" else lang,
            ),
        )

    def _outputs(self, src: str, fmt: str) -> list[str] | None:
        """The subtitle files to write (two for SRT + VTT); None if the user backs out."""
        exts = {
            "srt": [".srt"],
            "vtt": [".vtt"],
            "both": [".srt", ".vtt"],
            "txt": [".txt"],
            "words": [".mp4"],
        }[fmt]
        base = os.path.splitext(self.out_row.path or self._suggest())[0]
        first = self.confirm_output(base + exts[0], [src], default_ext=exts[0])
        if not first:
            return None
        base = os.path.splitext(first)[0]
        outputs = [base + e for e in exts]
        self.out_row.set(outputs[0])
        return outputs

    def _transcribed(self, job: _Transcription, key: str, tid: str, rc: int) -> None:
        """Back to ready; on success, the follow-up buttons light up."""
        self.btn_render.config(
            text=t("auto_subs.generate_subtitles_2"), command=self._run, state="normal"
        )
        self.models.fill(key)
        self.last_task = self.task(tid)
        outputs = job.outputs
        if rc == 0:
            self._last_subs = outputs[0]
            self._last_lang = "en" if job.opts.translate else job.detected
            if outputs[0].endswith((".srt", ".vtt")):
                for btn in (self.burn_btn, self.mux_btn, self.edit_btn):
                    btn.config(state="normal")
            self.log_tagged(self.console, "Saved: " + ", ".join(outputs), "success")
        self.show_result(rc, outputs[0])

    # ── follow-ups ───────────────────────────────────────────────────────────

    def _hand_over(self, tool: ToolId) -> None:
        """The subtitles just made, and their video, to the Hard-Subber or the Subtitle Editor."""
        subs, src = self._last_subs, self.src_row.path
        if not subs or not os.path.isfile(subs):
            return
        page = self.goto_tool(tool)
        if isinstance(page, TakesSubtitles):
            page.take_subtitles(src, subs)

    def _mux(self) -> None:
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
        lang = _iso639_2(getattr(self, "_last_lang", "") or "")
        n = len([st for st in info.streams if st.type == "subtitle"])  # new track goes after these
        cmd = subs_ops.add_track_cmd(src, subs, out, lang, after=n)
        self.run_ffmpeg(
            cmd,
            self.console,
            on_done=lambda rc: self.show_result(rc, out),
            btn=self.mux_btn,
            duration=info.duration or None,
            output=out,
            inputs=[src, subs],
            name="Add subtitle track",
        )


_ISO2_TO_3 = {
    "en": "eng",
    "es": "spa",
    "fr": "fra",
    "de": "deu",
    "it": "ita",
    "pt": "por",
    "nl": "nld",
    "pl": "pol",
    "ru": "rus",
    "uk": "ukr",
    "tr": "tur",
    "ar": "ara",
    "fa": "fas",
    "hi": "hin",
    "bn": "ben",
    "ur": "urd",
    "ja": "jpn",
    "ko": "kor",
    "zh": "zho",
    "vi": "vie",
    "th": "tha",
    "id": "ind",
    "ms": "msa",
    "tl": "tgl",
    "sw": "swa",
    "ro": "ron",
    "el": "ell",
    "cs": "ces",
    "sv": "swe",
    "da": "dan",
    "no": "nor",
    "fi": "fin",
    "hu": "hun",
    "he": "heb",
}


def _iso639_2(code: str) -> str:
    return _ISO2_TO_3.get(code, "und")
