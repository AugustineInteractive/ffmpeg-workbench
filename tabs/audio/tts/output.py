"""TTS Voice-Over: where the speech goes - saved alone in a chosen format, or put
on a video (where; mixed with, replacing or ducking its sound) - and the extra options."""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable

from core.i18n import t, t_or
from core.ops import voiceover as vo
from core.scaling import px
from tabs.audio.tts.shared import SPEECH_FORMATS
from tabs.base_tab import CLR, MONO_FONT, UI_FONT
from tabs.kit import dialogs
from tabs.kit.time_fields import MomentPicker
from tabs.kit.tktyped import on_write, set_enabled
from tabs.kit.widgets import ChoiceBox
from tabs.widgets import SaveRow


def _label(row: tk.Misc, key: str) -> None:
    tk.Label(row, text=t(key), width=16, anchor="e").pack(side="left")


def _line(box: tk.Misc, pady: int = 2) -> tk.Frame:
    row = tk.Frame(box)
    row.pack(fill="x", pady=px(pady))
    return row


class OutputMode:
    """Alone or on a video (*on_mode* shows or hides the video's box), the
    speech's format, and the file to save."""

    def __init__(self, parent: tk.Misc, on_mode: Callable[[], object]) -> None:
        self.box = tk.LabelFrame(
            parent, text=f"  🎧  {t('tts.output_mode_section')}  ", padx=px(14), pady=px(8)
        )
        self.box.pack(fill="x", padx=px(16), pady=px(4))
        self.mode = tk.StringVar(value="standalone")
        row = tk.Frame(self.box)
        row.pack(fill="x")
        for key, value in (
            ("tts.standalone_option", "standalone"),
            ("tts.burn_into_video_option", "video"),
        ):
            tk.Radiobutton(
                row,
                text=t(key),
                variable=self.mode,
                value=value,
                command=on_mode,
                font=(UI_FONT, 10),
            ).pack(side="left", padx=px(12))
        self.fmt_row = _line(self.box, 4)
        _label(self.fmt_row, "tts.audio_format_label")
        self.fmt = ChoiceBox(self.fmt_row, SPEECH_FORMATS, vo.SpeechFormat.MP3_320, width=18)
        self.fmt.pack(side="left", padx=px(8))
        # the speech on its own: into a video it is always AAC
        on_write(self.mode, lambda: set_enabled(not self.on_video(), self.fmt_row))
        self.out = tk.StringVar()
        SaveRow(self.box, t("common.output_file"), self.out, kind="media", ext=self.ext).pack(
            fill="x", pady=px(4)
        )

    def on_video(self) -> bool:
        return self.mode.get() == "video"

    def ext(self) -> str:
        """A video, or the speech alone in the chosen format."""
        return ".mp4" if self.on_video() else vo.SPEECH_EXT[self.fmt.value]


class VideoBox:
    """The video the speech goes on: the file, when the speech starts, mixed or
    replacing its sound (and how loud the original stays), and how the video is
    written.  Shown only for "on a video"."""

    def __init__(self, parent: tk.Misc, on_video: Callable[[str], object]) -> None:
        self._on_video = on_video
        self.box = tk.LabelFrame(
            parent, text=f"  🎬  {t('tts.video_section')}  ", padx=px(14), pady=px(8)
        )
        row = _line(self.box)
        _label(row, "tts.source_video_label")
        self.path = tk.StringVar()
        tk.Entry(row, textvariable=self.path, width=52, relief="flat").pack(side="left", padx=px(8))
        tk.Button(row, text=t("btn.browse"), command=self._browse).pack(side="left")
        row = _line(self.box)
        _label(row, "tts.insert_at_label")
        self.timestamp = MomentPicker(row, value="0", width=10)
        self.timestamp.pack(side="left", padx=px(8))
        tk.Label(row, text=t("tts.insert_hint"), fg=CLR["fgdim"], font=(UI_FONT, 9)).pack(
            side="left"
        )
        row = _line(self.box)
        _label(row, "tts.audio_mode_label")
        self.mix_mode = tk.StringVar(value="mix")
        for value, key in (
            ("mix", "tts.mix_option"),
            ("replace", "tts.replace_option"),
            ("duck", "tts.duck_option"),
        ):
            tk.Radiobutton(row, text=t(key), variable=self.mix_mode, value=value).pack(
                side="left", padx=px(8)
            )
        self._build_original_volume()
        row = _line(self.box)
        _label(row, "tts.video_output")
        outs = {
            vo.VideoOut.COPY: t_or(
                "tts.copy_video_stream", "Copy video stream  (fast, no re-encode)"
            ),
            vo.VideoOut.CRF18: t("tts.re_encode_h_264_crf_18_high_quality"),
            vo.VideoOut.CRF23: t("tts.re_encode_h_264_crf_23_balanced"),
        }
        self.fmt = ChoiceBox(row, outs, vo.VideoOut.COPY, width=38)
        self.fmt.pack(side="left", padx=px(8))

    def _build_original_volume(self) -> None:
        """The original sound's volume: for mixing (and, ducking, while the voice speaks)."""
        self.orig_row = _line(self.box)
        _label(self.orig_row, "tts.orig_vol_label")
        self.orig_vol = tk.DoubleVar(value=0.5)
        tk.Scale(
            self.orig_row,
            variable=self.orig_vol,
            from_=0,
            to=1.0,
            resolution=0.05,
            orient="horizontal",
            length=px(180),
        ).pack(side="left", padx=px(8))
        shown = tk.Label(self.orig_row, text="50%", fg=CLR["accent"], font=(MONO_FONT, 9), width=6)
        shown.pack(side="left")
        on_write(self.orig_vol, lambda: shown.config(text=f"{int(self.orig_vol.get() * 100)}%"))
        self._orig_hint = tk.Label(
            self.orig_row,
            text=t("tts.original_video_audio_when_mixing"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
        )
        self._orig_hint.pack(side="left", padx=px(6))
        on_write(self.mix_mode, self._mode_changed)

    def _mode_changed(self) -> None:
        """Mixing and ducking only: "replace" drops the original sound."""
        set_enabled(self.keeps_original(), self.orig_row)
        duck = self.mix_mode.get() == "duck"
        hint = "tts.duck_level_hint" if duck else "tts.original_video_audio_when_mixing"
        self._orig_hint.config(text=t(hint))

    def keeps_original(self) -> bool:
        """The video's own sound is heard (mixed, or ducked under the voice)."""
        return self.mix_mode.get() != "replace"

    def show(self, shown: bool, after: tk.Misc) -> None:
        """Shown (right after *after*) or hidden."""
        if shown:
            self.box.pack(fill="x", padx=px(16), pady=px(4), after=after)
        else:
            self.box.pack_forget()

    def _browse(self) -> None:
        p = dialogs.askopenfilename(
            filetypes=[("Video", "*.mp4 *.mov *.mkv *.avi *.webm"), ("All", t("ducker.item_2"))]
        )
        self.set(p)

    def set(self, p: str) -> None:
        if p:
            self.path.set(p)
            self._on_video(p)


class Extras:
    """Subtitles alongside, loudness levelling and silence before and after."""

    def __init__(self, parent: tk.Misc) -> None:
        box = tk.LabelFrame(
            parent, text=f"  {t('tts.extra_options_section')}  ", padx=px(14), pady=px(8)
        )
        box.pack(fill="x", padx=px(16), pady=px(4))
        self.srt = tk.BooleanVar(value=False)
        self.normalise = tk.BooleanVar(value=True)
        for key, var in (
            ("tts.export_srt_subtitle_file_alongside_output", self.srt),
            ("tts.auto_normalise_tts_audio_to_16_lufs_broadcast_st", self.normalise),
        ):
            tk.Checkbutton(_line(box), text=t(key), variable=var, font=(UI_FONT, 10)).pack(
                side="left"
            )
        row = _line(box)
        tk.Label(row, text=t("tts.silence_padding")).pack(side="left")
        self.pad_before = tk.StringVar(value="0.0")
        self.pad_after = tk.StringVar(value="0.3")
        for key, var, pad in (
            ("tts.before", self.pad_before, (8, 2)),
            ("tts.s_after", self.pad_after, (4, 2)),
        ):
            tk.Label(row, text=t(key), fg=CLR["fgdim"]).pack(side="left", padx=px(*pad))
            tk.Entry(row, textvariable=var, width=5, relief="flat").pack(side="left")
        tk.Label(row, text="s", fg=CLR["fgdim"]).pack(side="left", padx=px(2))
        tk.Label(
            row,
            text=t("tts.adds_silence_before_after_speech_in_the_output_f"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
        ).pack(side="left", padx=px(8))

    def pads(self) -> tuple[float, float]:
        """Silence before and after (ValueError when one isn't a number)."""
        return (
            max(0.0, float(self.pad_before.get() or 0)),
            max(0.0, float(self.pad_after.get() or 0)),
        )


def default_speech_path(fmt: vo.SpeechFormat) -> str:
    """Where speech saved alone goes when no file is named."""
    return os.path.join(os.path.expanduser("~"), "voiceover" + vo.SPEECH_EXT[fmt])
