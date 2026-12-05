"""Audio Converter: the trim, effects (fades, volume, speed, normalising, silence,
ReplayGain), size-limit and metadata sections - each builds its box, owns its
settings and reads them into plain values (core/ops/audio_export.py checks them)."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Mapping
from functools import partial

from core.i18n import t, t_or
from core.ops import audio_export as ae
from core.scaling import px
from tabs.audio.exporter.quality import bold, hint, line
from tabs.audio.exporter.shared import SizeUnit
from tabs.base_tab import CLR, UI_FONT, make_section
from tabs.kit.tktyped import on_write
from tabs.kit.widgets import ChoiceBox


def entry(parent: tk.Misc, var: tk.StringVar, width: int, padx: int = 4) -> None:
    tk.Entry(
        parent,
        textvariable=var,
        width=width,
        relief="flat",
        bg=CLR["input_bg"],
        fg=CLR["input_fg"],
        insertbackground=CLR["accent"],
        font=(UI_FONT, 9),
    ).pack(side="left", padx=px(padx))


def tick(parent: tk.Misc, key: str, var: tk.BooleanVar, padx: int | tuple[int, int] = 0) -> None:
    pad = px(*padx) if isinstance(padx, tuple) else px(padx)
    tk.Checkbutton(
        parent,
        text=t(key),
        variable=var,
        bg=CLR["bg"],
        fg=CLR["fg"],
        selectcolor=CLR["input_bg"],
        activebackground=CLR["bg"],
    ).pack(side="left", padx=pad)


class TrimPanel:
    """Keep only from a start to an end (blank: the whole file)."""

    def __init__(self, inner: tk.Misc) -> None:
        row = line(make_section(inner, title=t("exporter.section.trim")))
        self.start = tk.StringVar(value="")
        self.end = tk.StringVar(value="")
        bold(row, t("exporter.start_label"))
        entry(row, self.start, 12)
        hint(row, t("exporter.time_hint"), (0, 16))
        bold(row, t("exporter.end_label"))
        entry(row, self.end, 12)
        hint(row, t("exporter.blank_hint"))

    def span(self) -> tuple[float, float | None]:
        return ae.span(self.start.get(), self.end.get())


class EffectsPanel:
    """Fades, a volume change, the speed, loudness or peak normalising, silence
    trimmed from the ends, and ReplayGain tags."""

    def __init__(self, inner: tk.Misc) -> None:
        sec = make_section(inner, title=t("exporter.section.effects"))
        r0 = line(sec)
        self.fade_in = tk.StringVar(value="0")
        self.fade_out = tk.StringVar(value="0")
        bold(r0, t("exporter.fade_in"))
        entry(r0, self.fade_in, 6)
        hint(r0, t("exporter.sec"), (0, 16))
        bold(r0, t("exporter.fade_out"))
        entry(r0, self.fade_out, 6)
        hint(r0, t("exporter.sec"))
        r1 = line(sec)
        bold(r1, t("exporter.volume_adjust"))
        self.volume = tk.StringVar(value="0")
        entry(r1, self.volume, 6)
        hint(r1, t("exporter.volume_hint"))
        speed = line(sec)
        bold(speed, t("exporter.speed"))
        self.speed = tk.StringVar(value="1")
        entry(speed, self.speed, 6)
        hint(speed, t("exporter.speed_hint"))
        r2 = line(sec)
        bold(r2, t("exporter.normalize"))
        self.norm = ChoiceBox(
            r2, {n: ae.NORMALISE_LABELS[n.value] for n in ae.NORMALISE}, ae.Normalise.NONE, width=22
        )
        self.norm.pack(side="left", padx=px(8))
        self._build_levels(sec)
        r3 = line(sec)
        self.strip_silence = tk.BooleanVar(value=False)
        self.replay_gain = tk.BooleanVar(value=False)
        tick(r3, "exporter.strip_silence", self.strip_silence)
        tick(r3, "exporter.replay_gain", self.replay_gain, (20, 0))

    def _build_levels(self, sec: tk.Misc) -> None:
        """The loudness target and true peak (the peak level, for peak normalising)."""
        opts = line(sec, 2)
        self.lufs = tk.StringVar(value="-16.0")
        self.tp = tk.StringVar(value="-1.5")
        for text, var, padx in (
            ("  " + t("exporter.target_lufs"), self.lufs, 0),
            (t("exporter.true_peak"), self.tp, 12),
        ):
            tk.Label(opts, text=text, font=(UI_FONT, 9), bg=CLR["bg"], fg=CLR["fg"]).pack(
                side="left", padx=px(padx, 0) if padx else 0
            )
            entry(opts, var, 7)
        tk.Label(opts, text="dBTP", font=(UI_FONT, 8), bg=CLR["bg"], fg=CLR["fgdim"]).pack(
            side="left"
        )

    def levels(self) -> tuple[float, float]:
        """(loudness target, true peak or peak level) for the normalising chosen."""
        norm = self.norm.value
        if norm is ae.Normalise.LOUDNESS:
            lufs = ae.number(self.lufs.get(), t("exporter.target_loudness"), -70, -5)
            return lufs, ae.number(self.tp.get(), t("exporter.true_peak_2"), -9, 0)
        if norm is ae.Normalise.PEAK:
            return -16.0, ae.number(self.tp.get(), t("exporter.peak_level"), -20, 0)
        return -16.0, -1.0


class SizePanel:
    """Aim at a file size: the bitrate is worked out from the length (lossy only).
    *on_limit* when it's ticked or unticked."""

    def __init__(self, inner: tk.Misc, on_limit: Callable[[], object]) -> None:
        self.row = line(make_section(inner, title=t("exporter.section.size")))
        self.on = tk.BooleanVar(value=False)
        tick(self.row, "exporter.target_max_size", self.on)
        on_write(self.on, on_limit)
        self.size = tk.StringVar(value="10")
        entry(self.row, self.size, 8)
        self.unit = ChoiceBox(self.row, {u: u.value for u in SizeUnit}, SizeUnit.MB, width=4)
        self.unit.pack(side="left", padx=px(4))
        hint(self.row, t("exporter.auto_calc_hint"), 8)

    def size_bytes(self) -> float:
        unit = 1024 * 1024 if self.unit.value is SizeUnit.MB else 1024
        return ae.number(self.size.get(), t("exporter.maximum_size"), 0.001, 1e6) * unit


def _fields() -> list[tuple[str, str, int]]:
    """(label, tag, width) of the metadata boxes, three to a row."""
    return [
        (t_or("exporter.title", "Title"), "title", 30),
        (t_or("exporter.artist", "Artist"), "artist", 30),
        (t_or("exporter.album", "Album"), "album", 30),
        (t_or("exporter.genre", "Genre"), "genre", 16),
        (t_or("exporter.year", "Year"), "date", 8),
        (t_or("exporter.track", "Track #"), "track", 6),
        (t_or("exporter.comment", "Comment"), "comment", 40),
    ]


class MetadataPanel:
    """The tags to write (blank ones filled from the source's), and whether the
    source's tags and cover picture are kept."""

    def __init__(self, inner: tk.Misc) -> None:
        sec = make_section(inner, title=t("exporter.section.metadata"))
        self.tags: dict[str, tk.StringVar] = {}
        fields = _fields()
        for first in range(0, len(fields), 3):
            row = line(sec, 2)
            for label, key, width in fields[first : first + 3]:
                var = tk.StringVar(value="")
                self.tags[key] = var
                tk.Label(row, text=label, font=(UI_FONT, 9), bg=CLR["bg"], fg=CLR["fg"]).pack(
                    side="left", padx=px(8, 0)
                )
                entry(row, var, width)
        opts = line(sec)
        self.strip_meta = tk.BooleanVar(value=False)
        self.strip_art = tk.BooleanVar(value=False)
        self.copy_meta = tk.BooleanVar(value=True)
        for key, var in (
            ("exporter.strip_all_meta", self.strip_meta),
            ("exporter.strip_art", self.strip_art),
            ("exporter.copy_meta", self.copy_meta),
        ):
            tick(opts, key, var, 8)

    def written(self) -> dict[str, str]:
        """The tags typed (blank ones left out)."""
        return {k: v.get().strip() for k, v in self.tags.items() if v.get().strip()}

    def fill_blanks(
        self, tags: Mapping[str, object], later: Callable[[Callable[[], object]], object]
    ) -> None:
        """The source's *tags* into the boxes still empty (*later(fn)* runs *fn* on the Tk thread)."""
        for key, var in self.tags.items():
            val = tags.get(key, tags.get(key.upper(), ""))
            if val and not var.get():
                later(partial(var.set, str(val)))
