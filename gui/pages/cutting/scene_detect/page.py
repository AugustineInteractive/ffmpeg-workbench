"""Scene Detector: the page

Find the cuts in a video, review them on the timeline and in a list (click to
see one), then split the video into one file per scene, save the list (CSV or
an EDL for editing programs), or embed the scenes as chapters.  It can also look
for black or frozen stretches instead - a check before delivering a video.

Splitting re-encodes by default so every file starts exactly on its cut (the
encoder is told to place a keyframe there); lossless splitting is offered too,
with cuts moving to the next keyframe.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any, ClassVar

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core.i18n import t
from core.ops import scenes
from core.queue_manager import Hooks
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, FolderBox, Job, Page
from gui.kit.preview import Preview
from gui.kit.time_fields import fps_of
from gui.kit.timeline import TimeRange
from gui.kit.var import BooleanVar, DoubleVar, StringVar
from gui.pages.cutting.scene_detect import use

if TYPE_CHECKING:
    from core.queue_manager import TaskContext


class SceneDetectPage(Page):
    TOOL = ToolId.SCENE_DETECTOR
    #: the folder box's text has always been saved as dir_var
    RECIPE_KEYS: ClassVar[dict[str, str]] = {"dir_row.var": "dir_var"}
    scenesChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self._info: ff.MediaInfo | None = None
        self.scenes: list[tuple[float, float]] = []
        self.found = "cuts"  # what the list holds: scenes, or black / frozen stretches
        self._chosen = -1
        self.preview = Preview()
        self.timeline = TimeRange(on_change=self._moved, show_handles=False)
        self.look_var = StringVar("cuts")
        self.sens_var = DoubleVar(0.3)
        self.min_var = StringVar("1.0")
        self.lossless_var = BooleanVar(False)
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1"))
        self.dir_row = FolderBox()
        self.detect_job = Job(self.cancel_render)
        self.look_var.trace_add("write", lambda *_: self._look_changed())
        self.main_action = self._split

    @property
    def dir_var(self) -> StringVar:
        return self.dir_row.var

    def transport(self) -> TimeRange:
        return self.timeline

    # ── what the QML shows ──────────────────────────────────────────────────
    def _g_rows(self) -> list[dict[str, Any]]:
        return [
            {"start": ff.format_time(a), "end": ff.format_time(b), "length": f"{b - a:.2f}s"}
            for a, b in self.scenes
        ]

    def _g_bands(self) -> list[dict[str, Any]]:
        return [{"start": a, "end": b, "label": str(i + 1)} for i, (a, b) in enumerate(self.scenes)]

    def _g_chosen(self) -> int:
        return self._chosen

    def _g_looks(self) -> list[dict[str, str]]:
        return [{"value": v, "text": t(f"scene_detect.look_{v}")} for v in scenes.LOOK_FOR]

    def _g_min_label(self) -> str:
        cuts = self.look_var.get() == "cuts"
        key = "lower_finds_more_cuts_shortest_scene_s" if cuts else "shortest_stretch_s"
        return t(f"scene_detect.{key}")

    rows = Property("QVariantList", _g_rows, notify=scenesChanged)  # type: ignore[assignment]
    bands = Property("QVariantList", _g_bands, notify=scenesChanged)  # type: ignore[assignment]
    chosen = Property(int, _g_chosen, notify=scenesChanged)  # type: ignore[assignment]
    looks = Property("QVariantList", _g_looks, constant=True)  # type: ignore[assignment]
    minLabel = Property(str, _g_min_label, notify=scenesChanged)  # type: ignore[assignment]

    @Slot()
    def detect(self) -> None:
        if self.detect_job.busy:
            self.detect_job.cancel()
        else:
            self._detect()

    @Slot(int)
    def choose(self, index: int) -> None:
        if 0 <= index < len(self.scenes):
            self._chosen = index
            a, b = self.scenes[index]
            self.timeline.seek(a + min(0.2, (b - a) / 2))
            self.scenesChanged.emit()

    @Slot(str)
    def act(self, what: str) -> None:
        actions: dict[str, Callable[[SceneDetectPage], object]] = {
            "chapters": use.chapters,
            "csv": use.save_csv,
            "edl": use.save_edl,
            "stills": use.save_stills,
        }
        actions[what](self)

    # ── detection ───────────────────────────────────────────────────────────
    def _look_changed(self) -> None:
        """Sensitivity is for scene changes; black / frozen only need a shortest length."""
        cuts = self.look_var.get() == "cuts"
        if not cuts and self.min_var.get().strip() == "1.0":
            self.min_var.set("0.5")
        elif cuts and self.min_var.get().strip() == "0.5":
            self.min_var.set("1.0")
        self.scenesChanged.emit()

    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        self.scenes = []
        self._chosen = -1
        dur = self._info.duration if self._info else 0.0
        self.timeline.set_duration(dur, fps_of(path))
        self.preview.load(path, dur, 0.0)
        self.scenesChanged.emit()
        if not self.dir_var.get().strip():
            from core.outputs import default_output_folder

            self.dir_var.set(default_output_folder(path))

    def _moved(self, _start: float, _end: float, pos: float) -> None:
        self.preview.show(pos)

    def _detect(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        try:
            min_len = common.number(
                self.min_var.get() or "0", t("scene_detect.shortest_scene"), 0, 3600
            )
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        thr = float(self.sens_var.get())
        look = self.look_var.get()
        result: dict[str, list[tuple[float, float]]] = {}

        def work(_p: object, _c: object, ctx: TaskContext) -> int:
            if look == "cuts":
                starts = scenes.detect(ctx, src, thr, min_len, info.duration)
                result["found"] = scenes.scene_ranges(starts, info.duration)
            else:
                result["found"] = scenes.find_problems(ctx, src, look, min_len, info.duration)
            return 0

        def on_complete(tid: str, rc: int) -> None:
            self.detect_job.done()
            if rc == 0:
                self._found(look, result.get("found", []))
            elif rc != -1:
                self.last_task = self.task(tid)
                self.show_result(rc)

        def on_start(_tid: str) -> None:
            self.detect_job.running()

        tid = self.enqueue_render(
            "Scene detection" if look == "cuts" else f"Looking for {look} parts",
            "",
            work=work,
            expected_duration=info.duration,
            inputs=[src],
            hooks=Hooks(on_start=on_start, on_complete=on_complete),
        )
        self.detect_job.queued(tid)

    def _found(self, look: str, found: list[tuple[float, float]]) -> None:
        self.scenes = found
        self.found = look
        self._chosen = -1
        self.scenesChanged.emit()
        key = "scenes_scenes_found" if look == "cuts" else f"{look}_found"
        self.log_line(t(f"scene_detect.{key}", scenes=len(self.scenes)), "success")

    # ── using them ──────────────────────────────────────────────────────────
    def need_scenes(self, *, cuts: bool = False) -> bool:
        if not self.scenes:
            dialogs.showwarning(t("common.warning"), t("scene_detect.find_the_scenes_first"))
            return False
        if cuts and self.found != "cuts":
            dialogs.showwarning(
                t("common.warning"), t("scene_detect.split_and_chapters_need_scenes")
            )
            return False
        return True

    def _split(self) -> None:
        use.split(self)
