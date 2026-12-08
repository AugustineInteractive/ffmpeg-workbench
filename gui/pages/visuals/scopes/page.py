"""gui/pages/visuals/scopes/page.py - Video Scopes

Live waveform, RGB parade, histogram, vectorscope and false-colour views of
any frame (scrub with the slider), PNG snapshots, and export of a "scope
video" with the scope beside or below the picture, or a 2x2 grid of all
four scopes for colourist-style review.  "Check the whole video" (check.py)
finds the stretches with blown highlights, a very dark picture or levels
outside broadcast range, and takes the scopes to them.
"""

from __future__ import annotations

import os

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core import tasks
from core.i18n import Labels, t
from core.ops import scopes as sc
from core.ops.shared import RenderJob
from core.proc import ProcResult
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.preview import Preview
from gui.kit.var import DoubleVar, StringVar
from gui.pages.visuals.scopes.check import LevelsCheck
from gui.pages.visuals.scopes.view import ScopeView

LAYOUTS = Labels(
    "scopes.layouts",
    {
        "side": "Scope to the right of the picture",
        "below": "Scope below the picture",
        "grid": "Picture + all four scopes (2×2 grid)",
        "only": "Scope only",
    },
)

#: the scopes' names and what they show, translated (core/ops/scopes.py keeps the English)
SCOPE_NAMES = Labels(
    "scopes.name",
    {
        "waveform": "Waveform (luma)",
        "parade": "RGB parade",
        "histogram": "Histogram (RGB)",
        "vectorscope": "Vectorscope",
        "falsecolor": "False colour (exposure)",
    },
)
SCOPE_HELP = Labels(
    "scopes.help",
    {
        "waveform": "Brightness across the frame. IRE scale: 0 = black, 100 = white; "
        "anything flat at the top or bottom is clipped.",
        "parade": "Red, green and blue waveforms side by side - level the three for a "
        "neutral white balance.",
        "histogram": "How many pixels sit at each level. Piled against an edge = clipping.",
        "vectorscope": "Hue (angle) and saturation (distance from centre); the targets mark "
        "the 75% colour bars. Skin tones sit near the line to the top left.",
        "falsecolor": "Exposure map: blue = shadows, green = mid-tones, red = highlights.",
    },
)
ICONS = {
    "waveform": "audio-waveform",
    "parade": "bar-chart-3",
    "histogram": "area-chart",
    "vectorscope": "radar",
    "falsecolor": "thermometer-sun",
}


class VideoScopesPage(Page):
    TOOL = ToolId.VIDEO_SCOPES
    sourceChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._info: ff.MediaInfo | None = None
        self.src_var = StringVar()
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self.scope_var = StringVar("waveform")
        self.picture = Preview()
        self.scope_view = ScopeView()
        self.pos_var = DoubleVar(0.0)
        self.check = LevelsCheck(self._check_source, self.jump_to)
        self.layout_var = StringVar(LAYOUTS["side"])
        self.encoder = EncoderBox(codecs=("h264", "hevc", "prores"), show_ten_bit=False)
        self.out_row = SaveBox(suggest=lambda: self.suggest_output(self.src_row.path, "scopes"))
        self.scope_var.trace_add("write", lambda *_: self._scope_changed())
        self.pos_var.trace_add("write", lambda *_: self._moved())
        self._scope_changed()
        self.main_action = self._render_video

    # what the QML shows ────────────────────────────────────────────────────
    def _g_scopes(self) -> list[dict[str, str]]:
        return [
            {"value": key, "text": SCOPE_NAMES.get(key, s.label), "icon": ICONS[key]}
            for key, s in sc.SCOPES.items()
        ]

    def _g_layouts(self) -> list[str]:
        return list(LAYOUTS.values())

    def _g_length(self) -> float:
        return self._info.duration if self._info else 0.0

    def _g_rate(self) -> float:
        v = self._info.video if self._info else None
        return v.fps if v is not None and v.fps else 25.0

    scopeChoices = Property("QVariantList", _g_scopes, constant=True)  # type: ignore[assignment]
    layoutChoices = Property("QVariantList", _g_layouts, constant=True)  # type: ignore[assignment]
    length = Property(float, _g_length, notify=sourceChanged)  # type: ignore[assignment]
    rate = Property(float, _g_rate, notify=sourceChanged)  # type: ignore[assignment]

    @Slot(str, result=str)
    def helpFor(self, key: str) -> str:
        return SCOPE_HELP.get(key, sc.SCOPES[key].help) if key in sc.SCOPES else ""

    @Slot()
    def snapshot(self) -> None:
        self._snapshot()

    @Slot(int)
    def stepFrames(self, frames: int) -> None:
        """, and . on the slider: a frame back or on (Shift: a second)."""
        at = float(self.pos_var.get()) + frames / self._g_rate()
        self.pos_var.set(max(0.0, min(at, self._g_length())))

    # ── behaviour ───────────────────────────────────────────────────────────
    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        dur = self._info.duration if self._info else 0.0
        self.sourceChanged.emit()
        self.pos_var.set(dur * 0.25)
        self.picture.load(path, dur, dur * 0.25)
        self.scope_view.load(path, dur, dur * 0.25)

    def _scope_changed(self) -> None:
        self.scope_view.set_scope(self.scope_var.get())

    def _moved(self) -> None:
        pos = float(self.pos_var.get())
        self.picture.show(pos)
        self.scope_view.show(pos)

    def jump_to(self, seconds: float) -> None:
        """Show the picture and its scope at *seconds*."""
        self.pos_var.set(seconds)

    def _check_source(self) -> tuple[str, float] | None:
        src = self.src_row.path
        info = common.check_source(self, src)
        return None if info is None else (src, info.duration)

    def _layout_key(self) -> str:
        label = self.layout_var.get()
        return next((k for k, v in LAYOUTS.items() if v == label), "side")

    def _snapshot(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        base = os.path.splitext(os.path.basename(src))[0]
        out = dialogs.ask_save(
            f"{base}_{self.scope_var.get()}.png", kind="image", defaultextension=".png"
        )
        if not out:
            return
        w, h = common.even_size(info)
        layout = "grid" if self._layout_key() == "grid" else "side"
        graph = sc.export_graph(self.scope_var.get(), layout, w, h)
        cmd = sc.snapshot_cmd(src, float(self.pos_var.get()), graph, out)

        def work() -> ProcResult[str]:
            return ff.capture(cmd, timeout=120)

        def done(res: ProcResult[str]) -> None:
            if res.returncode == 0 and os.path.isfile(out):
                self.log_line(t("scopes.snapshot_saved_out", out=out), "success")
            else:
                self.log_line(
                    "Snapshot failed: "
                    + ff.summarize_error((res.stderr or "").splitlines(), res.returncode),
                    "error",
                )

        tasks.submit(work, on_done=done, name="ScopeSnapshot")

    def _render_video(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        w, h = common.even_size(info)
        out = common.output_for(self, self.out_row, src, "scopes")
        if not out:
            return
        graph = sc.export_graph(self.scope_var.get(), self._layout_key(), w, h)
        common.render(
            self,
            RenderJob(src=src, info=info, out=out, graph=graph, name="Scope video"),
            encoder=self.encoder,
        )
