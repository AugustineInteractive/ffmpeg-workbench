"""gui/pages/social/shortifier.py - The Shortifier

One click from any video to the right shape for a platform: Shorts, TikTok,
Reels, square posts, widescreen... Fill the frame by cropping (choose which
part to keep), or fit the whole picture over a blurred, mirrored or solid
background.  Optional trim to the platform's length limit.
"""

from __future__ import annotations

from PySide6.QtCore import Property, Slot

from core import ffmpeg as ff
from core import ui
from core.i18n import Labels, t, t_or
from core.ops.shared import RenderJob
from core.ops.shortifier import (
    ANCHORS,
    PLATFORMS,
    faster,
    faster_audio_args,
    plan_length,
    reframe_graph,
    start_args,
)
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.compare import Compare
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.time_fields import Moment
from gui.kit.var import StringVar
from gui.kit.widgets import ColourBox

BACKGROUNDS = Labels(
    "shortifier.backgrounds",
    {
        "crop": "Fill the frame (crop the edges)",
        "blur": "Fit + blurred background",
        "mirror": "Fit + mirrored background",
        "black": "Fit + black bars",
        "white": "Fit + white bars",
        "colour": "Fit + colour of your choice",
    },
)

#: how ANCHORS is shown (in the current language)
ANCHOR_LABELS = Labels("shortifier.anchors", {k: v.label for k, v in ANCHORS.items()})

TOO_LONG = Labels(
    "shortifier.too_long",
    {
        "trim": "Trim it to the limit",
        "speed": "Speed it up to fit (up to 4×)",
        "keep": "Leave it as it is",
    },
)


def platform_label(key: str) -> str:
    name, w, h, limit = PLATFORMS[key]
    if key == "custom":
        return t_or("shortifier.custom_size", "Custom size")
    longest = f"{limit // 60}:{limit % 60:02d}"
    lim = ", " + t_or("shortifier.max_length", "max {time}").format(time=longest) if limit else ""
    return f"{name}  ({w}×{h}{lim})"


class ShortifierPage(Page):
    TOOL = ToolId.SHORTIFIER

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self._info: ff.MediaInfo | None = None
        self._job: str | None = None
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self.compare = Compare()
        self.platform_var = StringVar(platform_label("shorts"))
        self.cw_var, self.ch_var = StringVar("1080"), StringVar("1920")
        self.bg_var = StringVar(BACKGROUNDS["blur"])
        self.colour_btn = ColourBox("#1E1E1E", on_change=self._colour_chosen)
        self.anchor_var = StringVar(ANCHOR_LABELS["center"])
        self.too_long_var = StringVar(TOO_LONG["trim"])
        self.start = Moment(
            "0",
            source=lambda: self.src_row.path,
            here=lambda: self.compare.position,
            tip=t("shortifier.start_here_tip"),
        )
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1"), show_ten_bit=False)
        self.out_row = SaveBox(suggest=lambda: self.suggest_output(self.src_row.path, self._key()))
        for var in (self.platform_var, self.cw_var, self.ch_var, self.bg_var, self.anchor_var):
            var.trace_add("write", lambda *_: self._changed())
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_platforms(self) -> list[str]:
        return [platform_label(k) for k in PLATFORMS]

    def _g_backgrounds(self) -> list[str]:
        return list(BACKGROUNDS.values())

    def _g_anchors(self) -> list[str]:
        return list(ANCHOR_LABELS.values())

    def _g_too_long(self) -> list[str]:
        return list(TOO_LONG.values())

    platformChoices = Property("QVariantList", _g_platforms, constant=True)  # type: ignore[assignment]
    backgroundChoices = Property("QVariantList", _g_backgrounds, constant=True)  # type: ignore[assignment]
    anchorChoices = Property("QVariantList", _g_anchors, constant=True)  # type: ignore[assignment]
    tooLongChoices = Property("QVariantList", _g_too_long, constant=True)  # type: ignore[assignment]

    @Slot(result=bool)
    def custom(self) -> bool:
        return self._key() == "custom"

    @Slot(result=bool)
    def cropping(self) -> bool:
        return BACKGROUNDS.code_of(self.bg_var.get(), "blur") == "crop"

    # ────────────────────────────────────────────────────────────────────────
    def _key(self) -> str:
        return next(
            (k for k in PLATFORMS if platform_label(k) == self.platform_var.get()), "shorts"
        )

    def size(self) -> tuple[int, int]:
        key = self._key()
        if key == "custom":
            w = int(common.number(self.cw_var.get(), t("region_blur.width_col"), 16, 8192))
            h = int(common.number(self.ch_var.get(), t("region_blur.height_col"), 16, 8192))
            return w // 2 * 2, h // 2 * 2
        return PLATFORMS[key].width, PLATFORMS[key].height

    def graph(self) -> str:
        tw, th = self.size()
        mode = BACKGROUNDS.code_of(self.bg_var.get(), "blur")
        anchor = ANCHOR_LABELS.code_of(self.anchor_var.get(), "center")
        return reframe_graph(tw, th, mode, anchor, self.colour_btn.rgb)

    def _colour_chosen(self, _colour: str) -> None:
        """Picking a colour means a coloured background."""
        self.bg_var.set(BACKGROUNDS["colour"])
        self._changed()

    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        self.compare.load(path)
        self._changed()
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, self._key()))

    def _changed(self) -> None:
        if self._job is not None:
            ui.after_cancel(self._job)
        self._job = self.after(200, self._refresh)

    def _refresh(self) -> None:
        self._job = None
        try:
            g = self.graph()
        except ValueError:
            return
        # the preview takes a -vf chain: drop the [0:v] / [v] labels
        self.compare.set_filter(g.replace("[0:v]", "").replace("[v]", ""))

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        try:
            graph = self.graph()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        out = common.output_for(self, self.out_row, src, self._key())
        if not out:
            return
        try:
            start = self.start.seconds(0.0, t("shortifier.start_at")) or 0.0
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        if start >= info.duration > 0:
            dialogs.showwarning(t("common.warning"), t("shortifier.start_past_end"))
            return
        self._queue(src, info, out, graph, start)

    def _queue(self, src: str, info: ff.MediaInfo, out: str, graph: str, start: float) -> None:
        limit = PLATFORMS[self._key()].limit
        how = TOO_LONG.code_of(self.too_long_var.get(), "trim")
        plan = plan_length(info.duration, limit, how, start)
        audio = None
        if plan.speed > 1.0:
            graph = faster(graph, plan.speed)
            self.log_line(
                t_or("shortifier.speeding_up", "Playing {x:.2f}× as fast to fit {limit} s.").format(
                    x=plan.speed, limit=limit
                )
            )
            if info.has_audio:
                audio = faster_audio_args(plan.speed, common.container_of(out))
        if plan.cut_at is not None:
            self.log_line(t("shortifier.trimming_to_the_limit_s_limit", limit=limit))
        tw, th = self.size()
        self.log_line(f"{PLATFORMS[self._key()].name} · {tw}×{th}")
        common.render(
            self,
            RenderJob(
                src=src,
                info=info,
                out=out,
                graph=graph,
                name="Shortifier",
                limit=plan.cut_at,
                duration=plan.duration,
                audio=audio,
                pre_input=start_args(start),
            ),
            encoder=self.encoder,
        )
