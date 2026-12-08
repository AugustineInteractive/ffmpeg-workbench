"""gui/pages/visuals/effects/lab.py - the effects of one core.ops.fxlab group
("Stylize", "Distort & time") on the Special Effects page: the chosen one's
settings (made from its own list), a live before/after, where it goes (the whole
video, or only between two times, fading in and out; all the picture or a
shape) and how strongly, the encoder and the output."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from PySide6.QtCore import Property, QObject, Signal

from core import ffmpeg as ff
from core import ui
from core.i18n import t, t_or
from core.ops import fxlab as fl
from core.ops.fxlab_labels import BLEND_LABELS, BLURBS, CHOICES, NAMES, PARAMS, SHAPES
from core.ops.fxlab_sections import SECTIONS
from core.ops.shared import RenderJob
from gui.bridge import tidy
from gui.kit import common, dialogs
from gui.kit.compare import Compare
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, SaveBox
from gui.kit.time_fields import Moment, seconds_text
from gui.kit.var import BooleanVar, DoubleVar, StringVar, Var
from gui.kit.widgets import ColourBox

if TYPE_CHECKING:
    from gui.pages.visuals.effects.host import EffectsHost

Setting = DoubleVar | StringVar | ColourBox
#: the shape's sliders: (key, its label's key, English, where it starts)
SHAPE_SLIDERS = (
    ("cx", "fxlab.params.cx", "Centre - across (%):", 50.0),
    ("cy", "fxlab.params.cy", "Centre - down (%):", 50.0),
    ("w", "fxlab.shape_width", "Width (%):", 50.0),
    ("h", "fxlab.shape_height", "Height (%):", 50.0),
    ("feather", "fxlab.shape_feather", "Soft edge (%):", 20.0),
)


class Lab(QObject):
    """One group's effects (see the module's docstring); *tab* renders."""

    page_part = True
    changed = Signal()

    def __init__(self, tab: EffectsHost, group: str) -> None:
        super().__init__()
        self.tab = tab
        self.group = group
        self.effects = tuple(fl.BY_ID[e] for g, _s, ids in SECTIONS if g == group for e in ids)
        self.effect = self.effects[0]
        self.settings: dict[str, dict[str, Setting]] = {}  # effect id -> its settings
        self._size = (1920, 1080)
        self._preview_job: str | None = None
        self.src_row = FileBox(on_change=self._source_changed)
        self.src_var = self.src_row.var
        tab.sources.append(self.src_var)
        self.compare = Compare()
        self.whole_var = BooleanVar(True)
        self.from_at = Moment("0", source=lambda: self.src_row.path, fmt=seconds_text)
        self.to_at = Moment("", source=lambda: self.src_row.path, fmt=seconds_text)
        self.from_var, self.to_var = self.from_at.var, self.to_at.var
        self.fade_var = StringVar("0.5")
        self.mix_var = DoubleVar(100.0)
        self.blend_var = StringVar(BLEND_LABELS["normal"])
        self.shape_var = StringVar(SHAPES["frame"])
        self.shape_vars = {key: DoubleVar(start) for key, _k, _e, start in SHAPE_SLIDERS}
        for var in (self.mix_var, self.blend_var, self.shape_var, *self.shape_vars.values()):
            var.trace_add("write", lambda *_: self.schedule_preview())
        for var in (self.from_var, self.to_var):
            var.trace_add("write", lambda *_: self.whole_var.set(False))
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9", "prores"))
        self.out_row = SaveBox(
            suggest=lambda: self.tab.suggest_output(self.src_row.path, self.effect.id)
        )

    # QML ────────────────────────────────────────────────────────────────────
    def _g_heading(self) -> str:
        return NAMES[self.effect.id]

    def _g_about(self) -> str:
        return BLURBS[self.effect.id]

    def _g_params(self) -> list[dict[str, Any]]:
        mine = self._mine()
        out: list[dict[str, Any]] = []
        for p in self.effect.params:
            row: dict[str, Any] = {
                "kind": p.kind,
                "label": tidy(PARAMS[p.key]),
                "setting": mine[p.key],
            }
            if p.kind == "choice":
                row["choices"] = [CHOICES[c] for c in p.choices]
            elif p.kind == "number":
                row.update(lo=p.lo, hi=p.hi, step=p.step)
            out.append(row)
        return out

    def _g_vars(self) -> dict[str, QObject]:
        return {
            "whole": self.whole_var,
            "fade": self.fade_var,
            "mix": self.mix_var,
            "blend": self.blend_var,
            "shape": self.shape_var,
            **{f"shape_{k}": v for k, v in self.shape_vars.items()},
        }

    def _g_parts(self) -> dict[str, QObject]:
        return {
            "src_row": self.src_row,
            "compare": self.compare,
            "from": self.from_at,
            "to": self.to_at,
            "encoder": self.encoder,
            "out_row": self.out_row,
        }

    def _g_blends(self) -> list[str]:
        return list(BLEND_LABELS.values())

    def _g_shapes(self) -> list[str]:
        return list(SHAPES.values())

    def _g_sliders(self) -> list[dict[str, str]]:
        return [
            {"key": f"shape_{k}", "label": tidy(t_or(lk, en))} for k, lk, en, _s in SHAPE_SLIDERS
        ]

    heading = Property(str, _g_heading, notify=changed)  # type: ignore[assignment]
    about = Property(str, _g_about, notify=changed)  # type: ignore[assignment]
    params = Property("QVariantList", _g_params, notify=changed)  # type: ignore[assignment]
    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    parts = Property("QVariantMap", _g_parts, constant=True)  # type: ignore[assignment]
    blendChoices = Property("QVariantList", _g_blends, constant=True)  # type: ignore[assignment]
    shapeChoices = Property("QVariantList", _g_shapes, constant=True)  # type: ignore[assignment]
    shapeSliders = Property("QVariantList", _g_sliders, constant=True)  # type: ignore[assignment]

    # ── the settings ─────────────────────────────────────────────────────────
    def _mine(self) -> dict[str, Setting]:
        """The chosen effect's settings (made the first time it's shown)."""
        mine = self.settings.get(self.effect.id)
        if mine is None:
            mine = self.settings[self.effect.id] = {}
            for p in self.effect.params:
                mine[p.key] = self._make(p)
        return mine

    def _make(self, p: fl.Param) -> Setting:
        if p.kind == "colour":
            return ColourBox(str(p.default), on_change=lambda _c: self.schedule_preview())
        var: Var[Any] = (
            StringVar(CHOICES[str(p.default)])
            if p.kind == "choice"
            else DoubleVar(float(p.default))
        )
        var.trace_add("write", lambda *_: self.schedule_preview())
        return var  # type: ignore[return-value]

    def shape(self) -> fl.Shape:
        code = SHAPES.code_of(self.shape_var.get(), "frame")
        if code == "frame":
            return fl.FRAME
        v = {k: float(var.get()) for k, var in self.shape_vars.items()}
        return fl.Shape(
            code.removesuffix("_out"),
            v["cx"],
            v["cy"],
            v["w"],
            v["h"],
            v["feather"],
            invert=code.endswith("_out"),
        )

    def blend(self) -> str:
        return BLEND_LABELS.code_of(self.blend_var.get(), "normal")

    def values(self) -> dict[str, float | str]:
        """The chosen effect's settings, as core.ops.fxlab takes them."""
        out: dict[str, float | str] = {}
        mine = self._mine()
        for p in self.effect.params:
            s = mine.get(p.key)
            if isinstance(s, ColourBox):
                out[p.key] = s.colour
            elif isinstance(s, DoubleVar):
                out[p.key] = float(s.get())
            elif isinstance(s, StringVar):
                out[p.key] = CHOICES.code_of(s.get(), str(p.default))
        return out

    def set_value(self, key: str, value: float | str) -> None:
        """Set one of the chosen effect's settings (as the controls would)."""
        s = self._mine()[key]
        if isinstance(s, ColourBox):
            s.pick(str(value))
        elif isinstance(s, DoubleVar):
            s.set(float(value))
        else:
            s.set(CHOICES[str(value)])

    # ── choosing ─────────────────────────────────────────────────────────────
    def choose(self, effect_id: str) -> None:
        """Show effect *effect_id*."""
        self.effect = fl.BY_ID[effect_id]
        self._mine()
        self.changed.emit()
        self.schedule_preview()

    def next_effect(self, step: int = 1) -> str:
        """The next effect in the list (*step* -1: the one before); its id."""
        ids = [e.id for e in self.effects]
        i = ids.index(self.effect.id) if self.effect.id in ids else 0
        return ids[(i + step) % len(ids)]

    def load(self, path: str) -> None:
        self.src_row.set(path)
        self.src_row.flush()

    def _source_changed(self, path: str) -> None:
        info = ff.try_probe(path)
        if info is not None and info.has_video:
            self._size = common.even_size(info)
        if path != self.compare.view_before.path:
            self.compare.load(path)
        self.schedule_preview()
        if not self.out_row.path:
            self.out_row.set(self.tab.suggest_output(path, self.effect.id))
        self.tab.source_chosen(path)

    # ── the preview ─────────────────────────────────────────────────────────
    def schedule_preview(self) -> None:
        if self._preview_job is not None:
            ui.after_cancel(self._preview_job)
        self._preview_job = ui.after(200, self._update_preview)

    def _update_preview(self) -> None:
        self._preview_job = None
        if self.src_row.path:
            self.compare.set_filter(self.preview_chain())

    def preview_chain(self) -> str:
        """The effect alone (the preview always shows it, wherever it will go)."""
        return fl.chain(
            self.effect,
            self.values(),
            *self._size,
            mix=float(self.mix_var.get()) / 100,
            shape=self.shape(),
            blend=self.blend(),
        )

    # ── the render ──────────────────────────────────────────────────────────
    def window(self) -> fl.Window:
        """Where the effect goes, from the "Where" box (raises ValueError)."""
        if self.whole_var.get():
            return fl.Window()
        start = common.number(
            self.from_var.get().strip() or "0", t_or("fxlab.from", "From"), 0, 1e6
        )
        end_text = self.to_var.get().strip()
        end = common.number(end_text, t_or("fxlab.to", "to"), 0, 1e6) if end_text else None
        fade = common.number(self.fade_var.get().strip() or "0", t_or("fxlab.fade", "Fade"), 0, 60)
        if end is not None and end <= start:
            raise ValueError(
                t_or("fxlab.end_after_start", "The effect has to end after it starts.")
            )
        return fl.Window(start, end, fade)

    def render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self.tab, src)
        if info is None:
            return
        try:
            window = self.window()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        chain = fl.chain(
            self.effect,
            self.values(),
            *common.even_size(info),
            window,
            float(self.mix_var.get()) / 100,
            self.shape(),
            self.blend(),
        )
        out = common.output_for(self.tab, self.out_row, src, self.effect.id)
        if not out:
            return
        common.render(
            self.tab,
            RenderJob(
                src=src, info=info, out=out, chain=chain, name=f"Effect: {NAMES[self.effect.id]}"
            ),
            encoder=self.encoder,
        )
