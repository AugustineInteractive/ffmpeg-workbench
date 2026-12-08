"""gui/pages/visuals/green_key.py - Green Screen Keyer

Remove a green/blue (or any colour, or white/black) background and put the
subject over a video, an image, a solid colour - or keep it transparent
(ProRes 4444 .mov or VP9 .webm with alpha).

* The key colour is sampled automatically from the frame edges, and can be
  picked with the eyedropper by clicking the picture.
* Chroma keys add colour-spill suppression (despill).
* The background is scaled to cover the frame without distortion and runs
  at the foreground's frame rate; the result lasts as long as the
  foreground.
"""

from __future__ import annotations

import os
from functools import partial

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core import tasks, ui
from core.i18n import Labels, t
from core.ops import green_key as gk
from core.ops.shared import RenderJob, frame_rate
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.compare import Compare
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import BooleanVar, DoubleVar, IntVar, StringVar
from gui.kit.widgets import ColourBox

METHODS = Labels(
    "green_key.methods",
    {
        "chroma": "Chroma key (green / blue screens)",
        "color": "Colour key (any colour)",
        "luma_white": "Luma key - remove white",
        "luma_black": "Luma key - remove black",
    },
)
BACKGROUNDS = Labels(
    "green_key.backgrounds",
    {
        "file": "Video or image file",
        "color": "Solid colour",
        "alpha": "Transparent (keep alpha channel)",
    },
)


class GreenKeyerPage(Page):
    TOOL = ToolId.GREEN_SCREEN_KEYER

    bgChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self._info: ff.MediaInfo | None = None
        self._job: str | None = None
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self.bg_mode = StringVar(BACKGROUNDS["file"])
        self.bg_swatch = ColourBox("#202020", on_change=lambda _c: self._schedule())
        self.bg_row = FileBox(kind="visual", on_change=lambda _p: self._schedule())
        self.loop_var = BooleanVar(True)
        self.compare = Compare()
        self.method_var = StringVar(METHODS["chroma"])
        self.swatch = ColourBox("#00B140", on_change=lambda _c: self._schedule())
        self.sim_var = DoubleVar(0.12)
        self.blend_var = DoubleVar(0.08)
        self.shrink_var = IntVar(0)  # the matte's edge: pixels eaten, then feathered
        self.soften_var = DoubleVar(0.0)
        self.despill_var = BooleanVar(True)
        for var in (
            self.method_var,
            self.sim_var,
            self.blend_var,
            self.shrink_var,
            self.soften_var,
            self.despill_var,
        ):
            var.trace_add("write", lambda *_: self._schedule())
        self.bg_mode.trace_add("write", lambda *_: self._bg_mode_changed())
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9", "prores", "dnxhr"))
        self.out_row = SaveBox(suggest=lambda: self._suggest(self.src_row.path))
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_lists(self) -> dict[str, object]:
        return {
            "methods": list(METHODS.values()),
            "backgrounds": list(BACKGROUNDS.values()),
            "shrinkMax": gk.MAX_SHRINK,
        }

    def _g_bg(self) -> str:
        return self.bg_kind()

    lists = Property("QVariantMap", _g_lists, constant=True)  # type: ignore[assignment]
    bgKind = Property(str, _g_bg, notify=bgChanged)  # type: ignore[assignment]

    @Slot()
    def auto_detect(self) -> None:
        self._auto_sample(force=True)

    @Slot(float, float, float, float)
    def eyedrop(self, x: float, y: float, width: float, height: float) -> None:
        """A click at (x, y) on the picture, shown *width* x *height*: its colour keyed."""
        self._eyedropper(x, y, (width, height))

    # ── Settings → filters ───────────────────────────────────────────────────

    def method(self) -> str:
        label = self.method_var.get()
        return next((k for k, v in METHODS.items() if v == label), "chroma")

    def bg_kind(self) -> str:
        label = self.bg_mode.get()
        return next((k for k, v in BACKGROUNDS.items() if v == label), "file")

    def keyer(self) -> str:
        chain = gk.key_chain(
            self.method(),
            self.key_colour,
            self.sim_var.get(),
            self.blend_var.get(),
            self.despill_var.get(),
        )
        return gk.edge_chain(chain, int(self.shrink_var.get()), float(self.soften_var.get()))

    def preview_chain(self) -> str:
        info = self._info
        if info is None or not info.has_video:
            return ""
        kind, bg = self.bg_kind(), self.bg_row.path
        if kind == "file" and not (bg and os.path.isfile(bg)):
            kind = "alpha"  # no background yet: show the transparency
        return gk.preview_graph(
            kind, self.keyer(), common.even_size(info), frame_rate(info), bg, self.bg_colour
        )

    def _suggest(self, src: str) -> str:
        return self.suggest_output(src, "keyed", ".mov" if self.bg_kind() == "alpha" else ".mp4")

    # ── Behaviour ────────────────────────────────────────────────────────────

    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        self.compare.load(path)
        self._auto_sample()
        if not self.out_row.path:
            self.out_row.set(self._suggest(path))

    def _auto_sample(self, force: bool = False) -> None:
        path = self.src_row.path
        if not path or not os.path.isfile(path):
            return
        at = (self._info.duration * 0.1) if self._info else 0.0
        tasks.submit(
            partial(gk.sample_border_colour, path, at),
            on_done=partial(self._sampled, force),
            name="KeySample",
        )

    def _sampled(self, force: bool, colour: str | None) -> None:
        if colour and (force or gk.spill_type(colour)):
            self._set_key(colour)
            self.log(t("green_key.key_colour_sampled_from_the_frame_edges", colour=colour))
        elif force:
            self.log(t("green_key.could_not_detect_a_backdrop_colour_pick"))
        self._schedule()

    def _eyedropper(self, ex: float, ey: float, view: tuple[float, float]) -> None:
        info, path = self._info, self.src_row.path
        if info is None or not info.has_video or not path:
            return
        vw, vh = info.require_video().display_size
        pw, ph = view
        scale = min(pw / vw, ph / vh)
        iw, ih = vw * scale, vh * scale
        x = int((ex - (pw - iw) / 2) / scale)
        y = int((ey - (ph - ih) / 2) / scale)
        if not (0 <= x < vw and 0 <= y < vh):
            return
        x, y = min(max(x, 2), vw - 3), min(max(y, 2), vh - 3)
        tasks.submit(
            partial(gk.sample_point, path, self.compare.position, x, y),
            on_done=self._dropped,
            name="KeyEyedropper",
        )

    def _dropped(self, colour: str | None) -> None:
        if colour:
            self._set_key(colour)
            self._schedule()

    @property
    def key_colour(self) -> str:
        """The colour keyed out, RRGGBB."""
        return self.swatch.rgb

    @property
    def bg_colour(self) -> str:
        return self.bg_swatch.rgb

    def _set_key(self, colour: str) -> None:
        self.swatch.set(colour)

    def _bg_mode_changed(self) -> None:
        kind = self.bg_kind()
        self.bgChanged.emit()
        out = self.out_row.path
        if out:
            base, ext = os.path.splitext(out)
            if kind == "alpha" and ext.lower() not in (".mov", ".webm", ".mkv"):
                self.out_row.set(base + ".mov")
            elif kind != "alpha" and ext.lower() == ".mov" and base.endswith("_keyed"):
                self.out_row.set(base + ".mp4")
        self._schedule()

    def _schedule(self) -> None:
        if self._job is not None:
            ui.after_cancel(self._job)
        self._job = self.after(200, self._refresh)

    def _refresh(self) -> None:
        self._job = None
        self.compare.set_filter(self.preview_chain())

    # ── Render ───────────────────────────────────────────────────────────────

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src, what=t("green_key.foreground_label"))
        if info is None:
            return
        kind = self.bg_kind()
        bg = self.bg_row.path
        if kind == "file":
            if common.check_source(self, bg, what=t("green_key.background_label")) is None:
                return
        out = common.output_for(
            self, self.out_row, src, "keyed", inputs=[bg] if kind == "file" else []
        )
        if not out:
            return
        if kind == "alpha":
            self._render_alpha(src, out, info)
        else:
            self._render_over(src, out, info)

    def _render_alpha(self, src: str, out: str, info: ff.MediaInfo) -> None:
        if common.container_of(out) not in ("mov", "webm", "mkv"):
            dialogs.showwarning(
                t("common.warning"), t("green_key.transparent_video_needs_a_mov_prores_4444")
            )
            return
        self.log(t("green_key.keying_to_a_transparent_video"))
        self.run_ffmpeg(
            gk.transparent_cmd(src, out, self.keyer(), info),
            on_done=lambda rc: self.show_result(rc, out),
            duration=info.duration or None,
            output=out,
            inputs=[src],
            name="Green screen",
        )

    def _render_over(self, src: str, out: str, info: ff.MediaInfo) -> None:
        kind, bg = self.bg_kind(), self.bg_row.path
        still = False
        if kind == "file":
            bg_info = ff.try_probe(bg)
            still = bool(bg_info and bg_info.is_image) or bg.lower().endswith(gk.IMAGE_EXTS)
        backdrop = gk.Backdrop(
            kind=kind, colour=self.bg_colour, path=bg, still=still, loop=self.loop_var.get()
        )
        graph, extra_inputs = gk.composite_graph(
            backdrop, self.keyer(), common.even_size(info), frame_rate(info)
        )
        self.log(
            t(
                "green_key.keying_key_colour_method_var",
                key_colour=self.key_colour,
                method_var=self.method_var.get(),
            )
        )
        common.render(
            self,
            RenderJob(
                src=src,
                info=info,
                out=out,
                graph=graph,
                extra_inputs=extra_inputs,
                name="Green screen",
                inputs=[bg] if kind == "file" else [],
            ),
            encoder=self.encoder,
        )
