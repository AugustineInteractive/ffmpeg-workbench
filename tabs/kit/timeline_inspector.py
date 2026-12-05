"""
tabs/kit/timeline_inspector.py - the Timeline Editor's settings for the chosen
clip (tabs/timeline_editor.py is the page, core/timeline.py the project).

Only what fits the clip shows: timing and fades for all; trimming, speed and
volume for video and sound; the crossfade for main-track clips; an effect
(any of Special Effects', with its own settings) for pictures; size, place,
opacity and keyframes for overlays and text; the words and their look for text.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from dataclasses import asdict
from tkinter import ttk

from core import ass
from core import timeline as tl
from core.i18n import Labels, t_or
from core.ops import fxlab as fl
from core.scaling import px
from tabs.kit.effect_lab import CHOICES, NAMES, PARAMS
from tabs.kit.keyframes import KeyframePanel, NumberField
from tabs.kit.widgets import ColourButton

#: (attribute, label, low, high) of the number boxes, by what they apply to
_TIMING = (NumberField("start", "Starts at (s):", 0.0, 36000.0),)
_SOURCE = (
    NumberField("src_in", "From (s, in the source):", 0.0, 36000.0),
    NumberField("src_out", "To (s, 0 = the end):", 0.0, 36000.0),
    NumberField("speed", "Speed (×):", 0.1, 16.0),
    NumberField("volume", "Volume (1 = as it is):", 0.0, 4.0),
)
_LENGTH = (NumberField("length", "Length (s):", 0.1, 36000.0),)
_FADES = (
    NumberField("fade_in", "Fade in (s):", 0.0, 60.0),
    NumberField("fade_out", "Fade out (s):", 0.0, 60.0),
)
_PLACE = (
    NumberField("size", "Size (% of the width):", 1.0, 200.0),
    NumberField("x", "Centre - across (%):", -50.0, 150.0),
    NumberField("y", "Centre - down (%):", -50.0, 150.0),
    NumberField("opacity", "Opacity (0-1):", 0.0, 1.0),
)
_TEXT_PLACE = tuple(f for f in _PLACE if f.attr != "size")
#: the boxes' names, translated (the tables above keep the English)
FIELD_NAMES = Labels(
    "timeline.field",
    {
        "start": "Starts at (s):",
        "src_in": "From (s, in the source):",
        "src_out": "To (s, 0 = the end):",
        "speed": "Speed (×):",
        "volume": "Volume (1 = as it is):",
        "length": "Length (s):",
        "fade_in": "Fade in (s):",
        "fade_out": "Fade out (s):",
        "size": "Size (% of the width):",
        "x": "Centre - across (%):",
        "y": "Centre - down (%):",
        "opacity": "Opacity (0-1):",
        "crossfade": "Crossfade in (s):",
        "font_size": "Text size:",
    },
)


class ClipInspector(tk.Frame):
    """*edit(change)*: the page applies *change(clip)* to the chosen clip (with
    an undo step) and redraws; *here()*: the playhead (for keyframes)."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        edit: Callable[[Callable[[tl.Clip], object]], object],
        here: Callable[[], float],
        form_row: Callable[..., object],
    ) -> None:
        super().__init__(parent)
        self._edit, self._here, self._form_row = edit, here, form_row
        self.clip: tl.Clip | None = None
        self.track: tl.Track | None = None
        self.title = tk.Label(self, text="", font=("TkDefaultFont", 11, "bold"), anchor="w")
        self.title.pack(fill="x", padx=px(6), pady=px(4))
        self.body = tk.Frame(self)
        self.body.pack(fill="both", expand=True)
        self.show(None, None)

    def show(self, track: tl.Track | None, clip: tl.Clip | None) -> None:
        """Show *clip*'s settings (or the hint when nothing is chosen)."""
        self.track, self.clip = track, clip
        for child in self.body.winfo_children():
            child.destroy()
        if clip is None or track is None:
            self.title.config(text=t_or("timeline.choose_a_clip", "Click a clip to change it"))
            return
        self.title.config(text=tl.describe(clip))
        row = self._numbers(_TIMING, 0)
        if clip.kind in ("video", "audio"):
            row = self._numbers(_SOURCE, row)
        else:
            row = self._numbers(_LENGTH, row)
        row = self._numbers(_FADES, row)
        if track.kind == "main":
            row = self._numbers((NumberField("crossfade", "Crossfade in (s):", 0.0, 30.0),), row)
        if clip.kind == "text":
            row = self._text(row)
            row = self._numbers(_TEXT_PLACE, row)
        elif track.kind == "overlay":
            row = self._numbers(_PLACE, row)
        if clip.kind in ("video", "image"):
            row = self._effect(row)
        if clip.kind == "text" or track.kind == "overlay":
            self._keyframes(row)

    # ── controls ─────────────────────────────────────────────────────────────

    def _numbers(self, fields: tuple[NumberField, ...], row: int) -> int:
        assert self.clip is not None
        for attr, label, lo, hi in fields:
            var = tk.StringVar(value=f"{getattr(self.clip, attr):g}")
            entry = tk.Entry(self.body, textvariable=var, width=9)

            def apply(
                _e: object = None,
                a: str = attr,
                v: tk.StringVar = var,
                lo_: float = lo,
                hi_: float = hi,
            ) -> None:
                try:
                    value = min(max(float(v.get().replace(",", ".")), lo_), hi_)
                except ValueError:
                    return
                if abs(value - float(getattr(self.clip, a))) > 1e-9:
                    self._edit(lambda c: setattr(c, a, value))

            entry.bind("<Return>", apply)
            entry.bind("<FocusOut>", apply)
            self._form_row(self.body, row, FIELD_NAMES.get(attr, label), entry, label_width=24)
            row += 1
        return row

    def _text(self, row: int) -> int:
        assert self.clip is not None
        words = tk.Text(self.body, width=30, height=3, wrap="word")
        words.insert("1.0", self.clip.text)
        words.bind(
            "<FocusOut>",
            lambda _e: self._edit(lambda c: setattr(c, "text", words.get("1.0", "end").strip())),
        )
        self._form_row(self.body, row, t_or("timeline.field.text", "Words:"), words, label_width=24)
        font = tk.StringVar(value=self.clip.font)
        box = ttk.Combobox(
            self.body, textvariable=font, values=ass.families(), state="readonly", width=18
        )
        box.bind(
            "<<ComboboxSelected>>", lambda _e: self._edit(lambda c: setattr(c, "font", font.get()))
        )
        colour = ColourButton(
            self.body,
            self.clip.colour,
            show_hex=True,
            width=9,
            on_change=lambda col: self._edit(lambda c: setattr(c, "colour", col)),
        )
        self._form_row(
            self.body, row + 1, t_or("timeline.field.font", "Font:"), box, colour, label_width=24
        )
        return self._numbers((NumberField("font_size", "Text size:", 8.0, 400.0),), row + 2)

    def _effect(self, row: int) -> int:
        assert self.clip is not None
        none = t_or("timeline.no_effect", "(none)")
        names = [none] + [NAMES[e.id] for e in fl.EFFECTS]
        var = tk.StringVar(value=NAMES[self.clip.effect] if self.clip.effect in fl.BY_ID else none)
        box = ttk.Combobox(self.body, textvariable=var, values=names, state="readonly", width=26)

        def chosen(_e: object = None) -> None:
            eid = NAMES.code_of(var.get(), "")

            def use(c: tl.Clip) -> None:
                c.effect = eid
                c.effect_values = {}

            self._edit(use)
            self.show(self.track, self.clip)

        box.bind("<<ComboboxSelected>>", chosen)
        self._form_row(
            self.body, row, t_or("timeline.field.effect", "Effect:"), box, label_width=24
        )
        row += 1
        eff = fl.BY_ID.get(self.clip.effect)
        if eff is not None:
            for p in eff.params:
                self._form_row(self.body, row, PARAMS[p.key], self._param(p), label_width=24)
                row += 1
        return row

    def _param(self, p: fl.Param) -> tk.Widget:
        """One of the effect's settings, saved into the clip as it changes."""
        assert self.clip is not None
        current = self.clip.effect_values.get(p.key, p.default)

        def store(value: float | str) -> None:
            self._edit(lambda c: c.effect_values.__setitem__(p.key, value))

        if p.kind == "colour":
            return ColourButton(self.body, str(current), show_hex=True, width=9, on_change=store)
        if p.kind == "choice":
            var = tk.StringVar(value=CHOICES[str(current)])
            box = ttk.Combobox(
                self.body,
                textvariable=var,
                values=[CHOICES[c] for c in p.choices],
                state="readonly",
                width=22,
            )
            box.bind(
                "<<ComboboxSelected>>", lambda _e: store(CHOICES.code_of(var.get(), str(p.default)))
            )
            return box
        num = tk.DoubleVar(value=float(current))
        scale = tk.Scale(
            self.body,
            variable=num,
            from_=p.lo,
            to=p.hi,
            resolution=p.step,
            orient="horizontal",
            length=px(170),
        )
        scale.bind("<ButtonRelease-1>", lambda _e: store(float(num.get())))
        return scale

    def _keyframes(self, row: int) -> None:
        assert self.clip is not None
        clip = self.clip

        def start() -> object:
            from core import keyframes as kf

            return kf.Key(0.0, clip.x, clip.y, 100.0, 0.0, clip.opacity)

        def changed() -> None:
            keys = [asdict(k) for k in panel.key_list] if panel.active else []
            self._edit(lambda c: setattr(c, "keys", keys))

        panel = KeyframePanel(
            self.body,
            here=lambda: max(0.0, self._here() - clip.start),  # keyframe times are the clip's own
            start=start,  # type: ignore[arg-type]
            on_change=changed,
        )
        panel.grid(row=row, column=0, columnspan=4, sticky="ew", pady=px(4))
        if clip.keys:
            from core import keyframes as kf

            panel.set_keys([kf.Key(**k) for k in clip.keys], notify=False)
