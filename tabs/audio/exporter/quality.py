"""Audio Converter: the format, quality (bitrate, VBR, bit depth, FLAC's
compression) and sample-rate sections - each builds its box and owns its settings."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from core.i18n import t
from core.ops import audio_export as ae
from core.scaling import px
from tabs.audio.exporter.shared import CHANNEL_LAYOUTS, SAMPLE_RATES
from tabs.base_tab import CLR, UI_FONT, make_section
from tabs.kit.widgets import ChoiceBox


def bold(parent: tk.Misc, text: str) -> tk.Label:
    """A setting's name, packed on the left."""
    label = tk.Label(parent, text=text, font=(UI_FONT, 9, "bold"), bg=CLR["bg"], fg=CLR["fg"])
    label.pack(side="left")
    return label


def hint(parent: tk.Misc, text: str, padx: int | tuple[int, int] = 0) -> None:
    pad = px(*padx) if isinstance(padx, tuple) else px(padx)
    tk.Label(parent, text=text, font=(UI_FONT, 8), bg=CLR["bg"], fg=CLR["fgdim"]).pack(
        side="left", padx=pad
    )


def line(box: tk.Misc, pady: int = 4, *, shown: bool = True) -> tk.Frame:
    row = tk.Frame(box, bg=CLR["bg"])
    if shown:
        row.pack(fill="x", pady=px(pady))
    return row


class FormatPanel:
    """The format, and whether it's lossy or lossless (*on_change* when picked)."""

    def __init__(self, inner: tk.Misc, on_change: Callable[[], object]) -> None:
        row = line(make_section(inner, title=t("exporter.section.format")))
        bold(row, t("exporter.format_label"))
        self.box = ChoiceBox(
            row,
            {f: ae.FORMAT_LABELS[f.value] for f in ae.FORMATS},
            ae.AudioFormat.MP3,
            width=16,
            on_change=lambda _fmt: on_change(),
        )
        self.box.pack(side="left", padx=px(8))
        self._note = tk.Label(
            row,
            text=t("exporter.lossy_note"),
            font=(UI_FONT, 8, "italic"),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        )
        self._note.pack(side="left", padx=px(8))

    @property
    def value(self) -> ae.AudioFormat:
        return self.box.value

    def spec(self) -> ae.FormatDef:
        return ae.FORMAT_DEFS[self.box.value]

    def show_note(self) -> None:
        fmt = self.box.value
        if self.spec().lossy:
            text = t("exporter.lossy_note")
        elif fmt in (ae.AudioFormat.WAV, ae.AudioFormat.AIFF):
            text = t("exporter.lossless_uncompressed")
        else:
            text = t("exporter.lossless_compressed")
        self._note.config(text=text)


def _radio(
    row: tk.Misc, key: str, var: tk.StringVar, value: str, command: Callable[[], object]
) -> tk.Radiobutton:
    return tk.Radiobutton(
        row,
        text=t(key),
        variable=var,
        value=value,
        bg=CLR["bg"],
        fg=CLR["fg"],
        selectcolor=CLR["input_bg"],
        activebackground=CLR["bg"],
        command=command,
    )


def _scale(row: tk.Misc, var: tk.IntVar, to: int) -> tk.Scale:
    return tk.Scale(
        row,
        from_=0,
        to=to,
        orient="horizontal",
        variable=var,
        length=px(200),
        bg=CLR["bg"],
        fg=CLR["fg"],
        highlightthickness=0,
    )


class QualityPanel:
    """CBR or VBR with the bitrate or VBR quality for lossy formats; the bit depth
    (and FLAC's compression) for lossless ones.  Only the rows for *fmt*'s
    format show; *on_toggled* after they change."""

    def __init__(
        self,
        inner: tk.Misc,
        fmt: FormatPanel,
        on_toggled: Callable[[], object],
    ) -> None:
        self._fmt = fmt
        self._on_toggled = on_toggled
        sec = make_section(inner, title=t("exporter.section.quality"))
        r0 = line(sec)
        bold(r0, t("exporter.mode_label"))
        self.mode = tk.StringVar(value="CBR")
        self.rb_cbr = _radio(r0, "exporter.cbr", self.mode, "CBR", self.toggle)
        self.rb_cbr.pack(side="left", padx=px(12, 4))
        self.rb_vbr = _radio(r0, "exporter.vbr", self.mode, "VBR", self.toggle)
        self.rb_vbr.pack(side="left", padx=px(4))
        self.cbr_row = line(sec)
        bold(self.cbr_row, t("exporter.bitrate_label"))
        self.bitrate = tk.StringVar(value="320k")
        self._bitrates = ttk.Combobox(
            self.cbr_row,
            textvariable=self.bitrate,
            values=list(ae.FORMAT_DEFS[ae.AudioFormat.MP3].bitrates),
            state="readonly",
            width=8,
        )
        self._bitrates.pack(side="left", padx=px(8))
        self._build_vbr(sec)
        self._build_lossless(sec)
        self.toggle()

    def _build_vbr(self, sec: tk.Misc) -> None:
        self.vbr_row = line(sec, shown=False)
        bold(self.vbr_row, t("exporter.vbr_quality"))
        self.vbr = tk.IntVar(value=2)
        self._vbr_scale = _scale(self.vbr_row, self.vbr, 9)
        self._vbr_scale.pack(side="left", padx=px(8))
        self._vbr_hint = tk.Label(
            self.vbr_row,
            text=t("exporter.0_best_9_smallest"),
            font=(UI_FONT, 8),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        )
        self._vbr_hint.pack(side="left", padx=px(4))

    def _build_lossless(self, sec: tk.Misc) -> None:
        self._depth_row = line(sec, shown=False)
        bold(self._depth_row, t("exporter.bit_depth"))
        self.depth = tk.StringVar(value="16-bit")
        self._depths = ttk.Combobox(
            self._depth_row,
            textvariable=self.depth,
            values=["16-bit", "24-bit", "32-bit"],
            state="readonly",
            width=12,
        )
        self._depths.pack(side="left", padx=px(8))
        self._comp_row = line(sec, shown=False)
        bold(self._comp_row, t("exporter.compression"))
        self.comp = tk.IntVar(value=5)
        self._comp_scale = _scale(self._comp_row, self.comp, 12)
        self._comp_scale.pack(side="left", padx=px(8))
        hint(self._comp_row, t("exporter.compression_hint"), 4)

    def toggle(self) -> None:
        """Show the controls that fit the format and the mode."""
        for row in (self.cbr_row, self.vbr_row, self._depth_row, self._comp_row):
            row.pack_forget()
        fd = self._fmt.spec()
        if fd.lossy:
            self._show_lossy(fd)
        else:
            self._show_lossless(fd)
        self._on_toggled()

    def _show_lossy(self, fd: ae.FormatDef) -> None:
        """CBR/VBR choice, and the bitrate list or the VBR quality scale."""
        self.rb_cbr.pack(side="left", padx=px(12, 4))
        self.rb_vbr.pack(side="left", padx=px(4))
        self._bitrates.config(values=fd.bitrates)
        self.bitrate.set(fd.default_br)
        has_vbr = fd.vbr_flag is not None
        if not has_vbr:
            self.mode.set("CBR")
        self.rb_vbr.config(state="normal" if has_vbr else "disabled")
        if self.mode.get() == "CBR" or not has_vbr:
            self.cbr_row.pack(fill="x", pady=px(4))
            return
        self.vbr_row.pack(fill="x", pady=px(4))
        lo, hi = fd.vbr_range
        self._vbr_scale.config(from_=lo, to=hi)
        self.vbr.set(fd.vbr_default)
        ogg = fd.ext == ".ogg"
        self._vbr_hint.config(
            text=f"{lo} = {'worst' if ogg else 'best'}, {hi} = {'best' if ogg else 'smallest'}"
        )

    def _show_lossless(self, fd: ae.FormatDef) -> None:
        """Bit depth, and FLAC's compression level."""
        self.rb_cbr.pack_forget()
        self.rb_vbr.pack_forget()
        if fd.bit_depths:
            self._depth_row.pack(fill="x", pady=px(4))
            self._depths.config(values=list(fd.bit_depths.keys()))
            self.depth.set(fd.default_depth)
        if self._fmt.value is ae.AudioFormat.FLAC:
            self._comp_row.pack(fill="x", pady=px(4))
            lo, hi = fd.compression_range
            self._comp_scale.config(from_=lo, to=hi)
            self.comp.set(fd.compression_default)

    def rate(self) -> tuple[str | None, str | None]:
        """(VBR quality, bitrate) for a lossy format with no size limit."""
        if self.mode.get() == "VBR" and self._fmt.spec().vbr_flag:
            return str(self.vbr.get()), None
        return None, self.bitrate.get()

    def depth_value(self) -> str:
        """A lossless format's sample format ("" for lossy ones)."""
        fd = self._fmt.spec()
        return "" if fd.lossy else fd.bit_depths.get(self.depth.get(), "")

    def compression(self) -> str:
        return str(self.comp.get()) if self._fmt.value is ae.AudioFormat.FLAC else "5"


class SamplePanel:
    """The sample rate and channel layout ("Auto" keeps the source's)."""

    def __init__(self, inner: tk.Misc) -> None:
        r0 = line(make_section(inner, title=t("exporter.section.sample")))
        bold(r0, t("exporter.sample_rate"))
        self.rate = tk.StringVar(value="Auto")
        ttk.Combobox(
            r0, textvariable=self.rate, values=list(SAMPLE_RATES), state="readonly", width=14
        ).pack(side="left", padx=px(8))
        bold(r0, t("exporter.channels")).pack(side="left", padx=px(20, 0))
        self.channels = tk.StringVar(value=CHANNEL_LAYOUTS.label("Auto (keep original)"))
        ttk.Combobox(
            r0, textvariable=self.channels, values=list(CHANNEL_LAYOUTS), state="readonly", width=20
        ).pack(side="left", padx=px(8))

    def sample_rate(self) -> str:
        return SAMPLE_RATES.get(self.rate.get(), "")

    def layout(self) -> str:
        return CHANNEL_LAYOUTS.get(self.channels.get()) or ""
