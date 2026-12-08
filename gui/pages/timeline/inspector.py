"""Timeline Editor: the chosen clip's settings (Tk's ClipInspector).

Only what fits the clip shows (core/timeline_fields.py): timing and fades for
all; trimming, speed and volume for video and sound; the crossfade for
main-track clips; an effect (any of Special Effects', with its own settings)
for pictures; size, place, opacity and keyframes for overlays and text; the
words and their look for text.

The values shown belong to the clip, not to the tool: they are kept where a
preset or a job file doesn't look (``_kept``, plain lists), so saving the
tool's settings never saves a clip's."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict
from types import SimpleNamespace
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import ass, ui
from core import keyframes as kf
from core import timeline as tl
from core import timeline_fields as tf
from core.i18n import t_or
from core.ops import fxlab as fl
from core.ops.fxlab_labels import CHOICES, NAMES, PARAMS
from gui.bridge import tidy
from gui.kit.keyframes import KeyframePanel
from gui.kit.var import DoubleVar, StringVar, Var
from gui.kit.widgets import ColourBox

Row = dict[str, Any]


class Inspector(QObject):
    """*edit(change)*: the page applies *change(clip)* to the chosen clip (with
    an undo step) and redraws; *here()*: the playhead (for keyframes)."""

    page_part = True
    changed = Signal()

    def __init__(
        self,
        *,
        edit: Callable[[Callable[[tl.Clip], object]], object],
        here: Callable[[], float],
    ) -> None:
        super().__init__()
        self._edit, self._here = edit, here
        self.clip: tl.Clip | None = None
        self.track: tl.Track | None = None
        self._loading = False
        self._param_job: str | None = None
        self._numbers: list[tuple[tf.NumberField, StringVar]] = []
        self._params: list[Row] = []
        keys = KeyframePanel(here=self._key_here, start=self._key_start, on_change=self._keyed)
        self._kept = SimpleNamespace(
            keys=keys,
            font=StringVar(),
            effect=StringVar(),
            colour=ColourBox("#FFFFFF", on_change=self._coloured),
        )
        self._kept.font.trace_add("write", lambda *_: self._font_chosen())
        self._kept.effect.trace_add("write", lambda *_: self._effect_chosen())

    # ── showing a clip ───────────────────────────────────────────────────────
    def show(self, track: tl.Track | None, clip: tl.Clip | None) -> None:
        """Show *clip*'s settings (or the hint when nothing is chosen)."""
        self.track, self.clip = track, clip
        self._loading = True
        try:
            if clip is not None and track is not None:
                self._load(track, clip)
        finally:
            self._loading = False
        self.changed.emit()

    def _load(self, track: tl.Track, clip: tl.Clip) -> None:
        fields = (
            tf.timing(track.kind, clip.kind)
            + tf.placing(track.kind, clip.kind)
            + (tf.FONT_SIZE if clip.kind == "text" else ())
        )
        self._numbers = [(f, StringVar(f"{getattr(clip, f.attr):g}")) for f in fields]
        k = self._kept
        k.font.set(clip.font)
        k.colour.set(clip.colour)
        none = t_or("timeline.no_effect", "(none)")
        k.effect.set(NAMES[clip.effect] if clip.effect in fl.BY_ID else none)
        self._params = self._make_params(clip)
        if clip.keys:
            k.keys.set_keys([kf.Key(**key) for key in clip.keys], notify=False)
        else:
            k.keys.on_var.set(False)
            k.keys.key_list = []
            k.keys.changed.emit()

    def _make_params(self, clip: tl.Clip) -> list[Row]:
        eff = fl.BY_ID.get(clip.effect)
        if eff is None or not tf.has_effect(clip.kind):
            return []
        return [self._param(p, clip.effect_values.get(p.key, p.default)) for p in eff.params]

    def _param(self, p: fl.Param, current: float | str) -> Row:
        """One of the effect's settings, saved into the clip as it changes."""
        row: Row = {"key": p.key, "label": tidy(PARAMS[p.key]), "kind": p.kind}
        if p.kind == "colour":
            row["colour"] = ColourBox(str(current), on_change=lambda c: self._store(p.key, c))
            return row
        var: Var[Any]
        if p.kind == "choice":
            var = StringVar(CHOICES[str(current)])
            row["choices"] = [CHOICES[c] for c in p.choices]
        else:
            var = DoubleVar(float(current))
            row.update(lo=p.lo, hi=p.hi, step=p.step)
        var.trace_add("write", lambda *_: self._param_moved(p, var))
        row["var"] = var
        return row

    # ── changes, into the clip ───────────────────────────────────────────────
    @Slot(str)
    def apply(self, attr: str) -> None:
        """A number box was left (or Enter pressed): its value into the clip."""
        found = next(((f, v) for f, v in self._numbers if f.attr == attr), None)
        if found is None or self.clip is None:
            return
        field, var = found
        value = tf.clamp(field, var.get())
        kind = type(getattr(self.clip, attr))
        if value is not None and abs(value - float(getattr(self.clip, attr))) > 1e-9:
            self._edit(lambda c: setattr(c, attr, kind(value)))
        var.set(f"{getattr(self.clip, attr):g}")

    @Slot(str)
    def setWords(self, text: str) -> None:
        words = text.strip()
        if self.clip is not None and words != self.clip.text:
            self._edit(lambda c: setattr(c, "text", words))

    def _font_chosen(self) -> None:
        font = self._kept.font.get()
        if not self._loading and self.clip is not None and font != self.clip.font:
            self._edit(lambda c: setattr(c, "font", font))

    def _coloured(self, colour: str) -> None:
        if not self._loading:
            self._edit(lambda c: setattr(c, "colour", colour))

    def _effect_chosen(self) -> None:
        if self._loading or self.clip is None:
            return
        eid = NAMES.code_of(self._kept.effect.get(), "")
        if eid == self.clip.effect:
            return

        def use(c: tl.Clip) -> None:
            c.effect = eid
            c.effect_values = {}

        self._edit(use)
        self.show(self.track, self.clip)

    def _param_moved(self, p: fl.Param, var: Var[Any]) -> None:
        if self._loading:
            return
        value: float | str = (
            CHOICES.code_of(str(var.get()), str(p.default)) if p.kind == "choice" else var.get()
        )
        if self._param_job is not None:
            ui.after_cancel(self._param_job)
        # a slider being dragged makes one undo step, when it stops
        self._param_job = ui.after(300, lambda: self._store(p.key, value))

    def _store(self, key: str, value: float | str) -> None:
        self._param_job = None
        if not self._loading and self.clip is not None:
            self._edit(lambda c: c.effect_values.__setitem__(key, value))

    # ── keyframes (their times are the clip's own) ──────────────────────────
    def _key_here(self) -> float:
        start = self.clip.start if self.clip is not None else 0.0
        return max(0.0, self._here() - start)

    def _key_start(self) -> kf.Key:
        c = self.clip
        if c is None:
            return kf.Key(0.0, 50.0, 50.0, 100.0, 0.0, 1.0)
        return kf.Key(0.0, c.x, c.y, 100.0, 0.0, c.opacity)

    def _keyed(self) -> None:
        if self._loading or self.clip is None:
            return
        panel = self._kept.keys
        keys = [asdict(k) for k in panel.key_list] if panel.active else []
        if keys != self.clip.keys:
            self._edit(lambda c: setattr(c, "keys", keys))

    # ── what QML reads ───────────────────────────────────────────────────────
    def _g_title(self) -> str:
        if self.clip is None:
            return t_or("timeline.choose_a_clip", "Click a clip to change it")
        return tl.describe(self.clip)

    def _fields(self, attrs: tuple[tf.NumberField, ...]) -> list[Row]:
        wanted = {f.attr for f in attrs}
        return [
            {"attr": f.attr, "label": tidy(tf.FIELD_NAMES.get(f.attr, f.label)), "var": v}
            for f, v in self._numbers
            if f.attr in wanted
        ]

    def _g_timing(self) -> list[Row]:
        if self.clip is None or self.track is None:
            return []
        return self._fields(tf.timing(self.track.kind, self.clip.kind))

    def _g_place(self) -> list[Row]:
        if self.clip is None or self.track is None:
            return []
        return self._fields(tf.placing(self.track.kind, self.clip.kind) + tf.FONT_SIZE)

    def _g_kind(self) -> str:
        return self.clip.kind if self.clip is not None else ""

    def _g_words(self) -> str:
        return self.clip.text if self.clip is not None else ""

    def _g_effect_on(self) -> bool:
        return self.clip is not None and tf.has_effect(self.clip.kind)

    def _g_keys_on(self) -> bool:
        c, tr = self.clip, self.track
        return c is not None and tr is not None and tf.has_keyframes(tr.kind, c.kind)

    def _g_effects(self) -> list[str]:
        return [t_or("timeline.no_effect", "(none)")] + [NAMES[e.id] for e in fl.EFFECTS]

    def _g_params(self) -> list[Row]:
        return self._params

    def _g_fonts(self) -> list[str]:
        fonts = ass.families()
        return fonts if self.clip is None or self.clip.font in fonts else [self.clip.font, *fonts]

    def _g_keys(self) -> QObject:
        return self._kept.keys

    def _g_font(self) -> QObject:
        return self._kept.font

    def _g_effect(self) -> QObject:
        return self._kept.effect

    def _g_colour(self) -> QObject:
        return self._kept.colour

    title = Property(str, _g_title, notify=changed)  # type: ignore[assignment]
    kind = Property(str, _g_kind, notify=changed)  # type: ignore[assignment]
    timing = Property("QVariantList", _g_timing, notify=changed)  # type: ignore[assignment]
    place = Property("QVariantList", _g_place, notify=changed)  # type: ignore[assignment]
    words = Property(str, _g_words, notify=changed)  # type: ignore[assignment]
    hasEffect = Property(bool, _g_effect_on, notify=changed)  # type: ignore[assignment]
    hasKeys = Property(bool, _g_keys_on, notify=changed)  # type: ignore[assignment]
    effects = Property("QVariantList", _g_effects, constant=True)  # type: ignore[assignment]
    params = Property("QVariantList", _g_params, notify=changed)  # type: ignore[assignment]
    fonts = Property("QVariantList", _g_fonts, notify=changed)  # type: ignore[assignment]
    keys = Property(QObject, _g_keys, constant=True)  # type: ignore[assignment]
    fontVar = Property(QObject, _g_font, constant=True)  # type: ignore[assignment]
    effectVar = Property(QObject, _g_effect, constant=True)  # type: ignore[assignment]
    colour = Property(QObject, _g_colour, constant=True)  # type: ignore[assignment]
