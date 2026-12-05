"""WebM Maker: the Advanced tab's left column - a size limit (with the bitrate it
leaves) or a quality (CRF), the speed preset, the codec and the sound."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from core.i18n import t, t_or
from core.ops import webm
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.kit.tktyped import on_write
from tabs.social.webm_maker.shared import (
    AUDIO_BITRATES,
    AUDIO_OPTIONS,
    QUALITY_LABELS,
    QUALITY_PRESETS,
    Loaded,
    QualityPreset,
)


def section(parent: tk.Misc, key: str, pady: int = 10) -> tk.LabelFrame:
    box = tk.LabelFrame(parent, text=f"  {t(key)}  ", padx=px(14), pady=px(pady))
    box.pack(fill="x", pady=px(0, 6))
    return box


class TargetBox:
    """Aim at a file size (the video bitrate it leaves shows), or untick it for a
    quality (CRF) seeded by the speed preset; then the speed preset itself.
    *audio_kbps* is the sound's bitrate (0: none)."""

    def __init__(self, left: tk.Misc, loaded: Loaded, audio_kbps: Callable[[], int]) -> None:
        self._loaded = loaded
        self._audio_kbps = audio_kbps
        box = section(left, "webm_maker.target_size_section")
        # defaults ON - preserves the behaviour from before it could be turned off
        self.limit_on = tk.BooleanVar(value=True)
        tk.Checkbutton(
            box,
            text=t("webm_maker.enable_size_limit_checkbox"),
            variable=self.limit_on,
            command=self._limit_toggled,
        ).pack(anchor="w", pady=px(0, 6))
        self._build_size(box)
        self._build_crf(box)
        self._build_preset(left)

    def _build_size(self, box: tk.LabelFrame) -> None:
        """The size, quick picks and the bitrate it leaves (shown while limited)."""
        self.size_controls = tk.Frame(box)
        self.size_controls.pack(fill="x")
        row = tk.Frame(self.size_controls)
        row.pack(fill="x")
        self.size_mb = tk.StringVar(value="8")
        tk.Entry(
            row, textvariable=self.size_mb, width=7, font=(UI_FONT, 14, "bold"), justify="center"
        ).pack(side="left")
        tk.Label(row, text="MB", font=(UI_FONT, 13)).pack(side="left", padx=px(4))
        quick = tk.Frame(self.size_controls)
        quick.pack(anchor="w", pady=px(6, 0))
        for mb in [4, 8, 10, 25, 50, 100, 200]:
            tk.Button(
                quick,
                text=t("webm_maker.mb_mb", mb=mb),
                width=6,
                bg="#333",
                fg=CLR["fg"],
                font=(UI_FONT, 8),
                command=lambda v=mb: self.size_mb.set(str(v)),
            ).pack(side="left", padx=px(2))
        self.budget = tk.Label(self.size_controls, text="", fg=CLR["fgdim"], font=(UI_FONT, 9))
        self.budget.pack(anchor="w", pady=px(4, 0))
        on_write(self.size_mb, self.update_budget)

    def _build_crf(self, box: tk.LabelFrame) -> None:
        """The quality (CRF), shown instead when there's no size limit."""
        self.crf_controls = tk.Frame(box)  # shown by _limit_toggled
        tk.Label(
            self.crf_controls, text=t("webm_maker.crf_section"), font=(UI_FONT, 10, "bold")
        ).pack(anchor="w")
        row = tk.Frame(self.crf_controls)
        row.pack(fill="x", pady=px(4, 0))
        self.crf = tk.IntVar(value=31)  # the preset reseeds it
        tk.Scale(
            row,
            variable=self.crf,
            from_=0,
            to=63,
            resolution=1,
            orient="horizontal",
            length=px(240),
            command=lambda _v: self.update_budget(),
        ).pack(side="left", padx=px(6))
        tk.Entry(row, textvariable=self.crf, width=4, justify="center").pack(side="left")
        tk.Label(
            self.crf_controls, text=t("webm_maker.crf_hint"), fg=CLR["fgdim"], font=(UI_FONT, 8)
        ).pack(anchor="w", pady=px(2, 0))

    def _build_preset(self, left: tk.Misc) -> None:
        box = section(left, "webm_maker.speed_section")
        self.quality = tk.StringVar(value=QUALITY_LABELS[3])
        presets = ttk.Combobox(
            box, textvariable=self.quality, values=QUALITY_LABELS, state="readonly", width=44
        )
        presets.pack(anchor="w")
        presets.bind("<<ComboboxSelected>>", lambda _e: self._preset_picked())
        tk.Label(
            box,
            text=t("webm_maker.lower_quality_faster_encode_higher_quality_very"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
        ).pack(anchor="w", pady=px(4, 0))

    def preset(self) -> QualityPreset:
        return next(p for p in QUALITY_PRESETS if p.label == self.quality.get())

    def _limit_toggled(self) -> None:
        """The size controls or the CRF - never both."""
        if self.limit_on.get():
            self.crf_controls.pack_forget()
            self.size_controls.pack(fill="x")
        else:
            self.size_controls.pack_forget()
            self.crf.set(self.preset().crf)
            self.crf_controls.pack(fill="x")
        self.update_budget()

    def _preset_picked(self) -> None:
        """A new speed preset reseeds the CRF while it shows."""
        if not self.limit_on.get():
            self.crf.set(self.preset().crf)

    def update_budget(self) -> None:
        """The video bitrate the size limit leaves for this source."""
        try:
            size_mb = float(self.size_mb.get())
        except ValueError:
            return
        dur = self._loaded.duration
        if dur > 0:
            kbps = webm.video_budget(size_mb, dur, self._audio_kbps())
            self.budget.config(
                text=t(
                    "webm_maker.video_kbps_0f_kbps_video_bitrate_size",
                    video_kbps=kbps,
                    size_mb=size_mb,
                    dur=dur,
                ),
                fg=CLR["accent"] if kbps > 100 else CLR["red"],
            )
        else:
            self.budget.config(
                text=t("webm_maker.load_a_source_file_to_see_bitrate_estimate"), fg=CLR["fgdim"]
            )

    def crf_value(self) -> int:
        try:
            return int(self.crf.get())
        except (ValueError, tk.TclError):
            raise ValueError("CRF must be a whole number between 0 and 63.") from None


class CodecBox:
    """VP9, VP8 or AV1 (*on_codec* when it changes), and two passes."""

    def __init__(self, left: tk.Misc, on_codec: Callable[[], object]) -> None:
        box = section(left, "webm_maker.video_codec_section")
        self.codec = tk.StringVar(value="VP9")
        for label, value in [
            (
                t_or(
                    "webm_maker.vp9_better_compression_recommended",
                    "VP9  (better compression, recommended)",
                ),
                "VP9",
            ),
            (
                t_or(
                    "webm_maker.vp8_wider_legacy_compatibility", "VP8  (wider legacy compatibility)"
                ),
                "VP8",
            ),
            (t("webm_maker.av1_smallest_files"), "AV1"),
        ]:
            tk.Radiobutton(
                box, text=label, variable=self.codec, value=value, command=on_codec
            ).pack(anchor="w", pady=px(1))
        self.two_pass = tk.BooleanVar(value=True)
        tk.Checkbutton(box, text=t("webm_maker.two_pass_checkbox"), variable=self.two_pass).pack(
            anchor="w", pady=px(6, 0)
        )


class SoundBox:
    """The sound's codec (or none) and bitrate; *on_change* when either changes."""

    def __init__(self, left: tk.Misc, on_change: Callable[[], object]) -> None:
        self._on_change = on_change
        box = section(left, "webm_maker.audio_section")
        self.codec = tk.StringVar(value=t_or("webm_maker.opus_recommended", "Opus  (recommended)"))
        codecs = ttk.Combobox(
            box,
            textvariable=self.codec,
            values=list(AUDIO_OPTIONS.keys()),
            state="readonly",
            width=28,
        )
        codecs.pack(side="left")
        codecs.bind("<<ComboboxSelected>>", self._codec_picked)
        tk.Label(box, text=t("webm_maker.bitrate")).pack(side="left", padx=px(12, 0))
        self.bitrate = tk.StringVar(value="128k")
        self.bitrate_cb = ttk.Combobox(
            box, textvariable=self.bitrate, values=AUDIO_BITRATES, state="readonly", width=7
        )
        self.bitrate_cb.pack(side="left", padx=px(4))

    def _codec_picked(self, *_: object) -> None:
        self.bitrate_cb.config(state="readonly" if self.encoder() is not None else "disabled")
        self._on_change()

    def encoder(self) -> str | None:
        """The sound's encoder (None: no sound)."""
        return AUDIO_OPTIONS.get(self.codec.get())

    def kbps(self) -> int:
        """The bitrate the size budget counts (0 without sound)."""
        return webm.audio_kbps(self.bitrate.get()) if self.encoder() else 0
