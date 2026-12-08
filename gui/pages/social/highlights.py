"""gui/pages/social/highlights.py - Auto Highlights

The liveliest moments of a long video found (core/ops/highlights.py), listed
best first with why they were picked, watched here, and then saved as clips,
joined into a reel, made into a short, or put on the Timeline Editor.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core.i18n import Labels, t, t_or
from core.queue_manager import TaskContext
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.page import FileBox, Page
from gui.kit.preview import Preview
from gui.kit.var import BooleanVar, IntVar, StringVar
from gui.kit.vision_gate import with_vision

if TYPE_CHECKING:
    from core.ops.highlights import Highlight

REASONS = Labels(
    "highlights.reason",
    {
        "laughter": "laughter",
        "cheering": "cheering, applause",
        "shouting": "shouting",
        "impact": "bangs and crashes",
        "loud": "a loud moment",
        "cuts": "fast cuts",
        "faces": "a face on screen",
        "speech": "lively talk",
    },
)


def _title() -> str:
    return t_or("tab.auto_highlights", "Auto Highlights")


def row_of(i: int, h: Highlight) -> dict[str, str]:
    """One line of the list: number, from - to, length, why."""
    why = ", ".join(REASONS[r] for r in h.reasons) or t_or("highlights.busy", "busy moment")
    return {
        "n": str(i + 1),
        "at": f"{ff.format_time(h.start)} - {ff.format_time(h.end)}",
        "length": f"{h.length:.0f} s",
        "why": why,
    }


def extend_selection(
    chosen: list[int], index: int, *, add: bool, span: bool, anchor: int
) -> list[int]:
    """The rows chosen after a click on *index* (Ctrl adds or takes away, Shift
    chooses everything from *anchor*), as a list's "extended" choosing works."""
    if span and anchor >= 0:
        lo, hi = sorted((anchor, index))
        return sorted(set(chosen) | set(range(lo, hi + 1))) if add else list(range(lo, hi + 1))
    if add:
        return sorted(set(chosen) ^ {index})
    return [index]


class AutoHighlightsPage(Page):
    TOOL = ToolId.AUTO_HIGHLIGHTS

    rowsChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        # (named after src_var, so 1.4's settings keep their name: src_var)
        self.video_row = FileBox(self.src_var, on_change=self._source_changed)
        self.length_var = IntVar(30)
        self.count_var = IntVar(8)
        self.speech_var = BooleanVar(True)
        self.preview = Preview(640, 360)
        self.found: list[Highlight] = []
        self._loaded = ""
        self._chosen: list[int] = []
        self._anchor = -1
        self.main_action = self.find

    # what the QML shows ────────────────────────────────────────────────────
    def _g_rows(self) -> list[dict[str, str]]:
        return [row_of(i, h) for i, h in enumerate(self.found)]

    def _g_chosen(self) -> list[int]:
        return list(self._chosen)

    rows = Property("QVariantList", _g_rows, notify=rowsChanged)  # type: ignore[assignment]
    chosenRows = Property("QVariantList", _g_chosen, notify=rowsChanged)  # type: ignore[assignment]

    @Slot(int, bool, bool)
    def pick(self, index: int, add: bool = False, span: bool = False) -> None:
        """A click on row *index* (*add*: Ctrl held, *span*: Shift held)."""
        if not 0 <= index < len(self.found):
            return
        self._chosen = extend_selection(
            self._chosen, index, add=add, span=span, anchor=self._anchor
        )
        if not span:
            self._anchor = index
        self.rowsChanged.emit()
        self._chosen_changed()

    def select(self, indexes: list[int]) -> None:
        """Choose these rows (as the Tk page's tree.selection_set)."""
        self._chosen = sorted(i for i in set(indexes) if 0 <= i < len(self.found))
        self._anchor = self._chosen[0] if self._chosen else -1
        self.rowsChanged.emit()
        self._chosen_changed()

    # ── finding ──────────────────────────────────────────────────────────────

    def _source_changed(self, path: str) -> None:
        if path == self._loaded:  # the same file again (the box and load_file both tell us)
            return
        self._loaded = path
        self.preview.load(path)
        self.found = []
        self._chosen = []
        self.rowsChanged.emit()

    def load_file(self, path: str) -> bool:
        self.src_var.set(path)
        self._source_changed(path)
        return True

    @Slot()
    def find(self) -> None:
        if common.check_source(self, self.src_var.get().strip()) is None:
            return
        with_vision(self._find_ready)

    def _find_ready(self) -> None:
        from core.ops import highlights as hl

        src = self.src_var.get().strip()
        length, count = float(self.length_var.get()), int(self.count_var.get())
        model = hl.speech_model() if self.speech_var.get() else ""
        results: list[Highlight] = []

        def work(ctx: TaskContext) -> None:
            spoken: list[tuple[float, float]] = []
            if model:
                ctx.log(t_or("highlights.listening", "Finding where sentences start and end…"))
                spoken = hl.sentences(src, ctx.span(0.0, 0.3), model)
            ctx.log(t_or("highlights.looking", "Listening and watching for lively moments…"))
            base = 0.3 if model else 0.0
            results.extend(
                hl.find(
                    src,
                    length=length,
                    count=count,
                    sentences=spoken,
                    progress=lambda f: ctx.progress(base + (1 - base) * f),
                    cancelled=ctx.cancelled,
                )
            )

        self.run_worker(
            work,
            on_done=lambda rc: self._show(rc, results),
            inputs=[src],
            name="Auto Highlights",
        )

    def _show(self, rc: int, results: list[Highlight]) -> None:
        if rc != 0:
            return
        self.found = results
        self._chosen = []
        self.rowsChanged.emit()
        if results:
            self.select([0])
        self.log_line(t_or("highlights.done", "Found {n} highlights.").format(n=len(results)))

    # ── using them ───────────────────────────────────────────────────────────

    def chosen(self) -> list[Highlight]:
        return [self.found[i] for i in self._chosen if i < len(self.found)]

    def _chosen_changed(self) -> None:
        picked = self.chosen()
        if picked:
            self.preview.show(picked[0].start)

    @Slot()
    def play(self) -> None:
        picked = self.chosen()
        if picked:
            self.preview.show(picked[0].start)
            self.after(300, lambda: self.preview.play(seconds=picked[0].length, loop=False))

    def _clip_path(self, n: int) -> str:
        return self.suggest_output(self.src_var.get().strip(), f"highlight{n}", ".mp4")

    def _need_found(self, text: str) -> bool:
        dialogs.showinfo(_title(), text)
        return False

    def save_clips(self, then: Callable[[int], object] | None = None) -> list[str]:
        """Each chosen highlight as its own file, beside the video; their paths."""
        from core.ops import trim

        src = self.src_var.get().strip()
        picked = self.chosen()
        info = ff.try_probe(src) if src else None
        if not picked or info is None:
            self._need_found(
                t_or(
                    "highlights.pick_first",
                    "Find the highlights, then choose one or more in the list.",
                )
            )
            return []
        outs = [self._clip_path(self.found.index(h) + 1) for h in picked]
        steps = [
            trim.encode_cmd(src, h.start, h.end, out, "mp4", "18", has_audio=info.has_audio)
            for h, out in zip(picked, outs, strict=True)
        ]
        done = then if then is not None else self._saved(outs[-1])
        self.run_ffmpeg_steps(
            steps, on_done=done, output=outs[-1], inputs=[src], name="Auto Highlights"
        )
        return outs

    @Slot()
    def saveClips(self) -> None:
        self.save_clips()

    @Slot()
    def make_reel(self) -> None:
        """The chosen highlights (all of them when none is chosen) as one video,
        in the order they happen, each dipping to black at its ends."""
        from core.ops import highlight_reel

        src = self.src_var.get().strip()
        picked = self.chosen() or self.found
        info = ff.try_probe(src) if src else None
        if not picked or info is None:
            self._need_found(t("highlights.find_them_first"))
            return
        out = self.confirm_output(self.suggest_output(src, "highlights", ".mp4"), [src])
        if not out:
            return
        spans = [(h.start, h.end) for h in picked]
        cmd, total = highlight_reel.reel_cmd(src, spans, out, has_audio=info.has_audio)
        self.log_line(t("highlights.making_reel", n=len(picked), total=ff.format_time(total)))
        self.run_ffmpeg(
            cmd,
            on_done=self._saved(out),
            duration=total,
            output=out,
            inputs=[src],
            name="Auto Highlights",
        )

    def _saved(self, last: str) -> Callable[[int], object]:
        return lambda rc: self.show_result(rc, last)

    @Slot()
    def to_shortifier(self) -> None:
        picked = self.chosen()[:1]
        if not picked:
            self.save_clips()
            return
        self.select([self.found.index(picked[0])])
        outs: list[str] = []

        def open_short(rc: int) -> None:
            shell = self.shell()
            if rc != 0 or shell is None or not outs:
                return
            page: Any = shell.show_page(ToolId.SHORTIFIER)
            if page is not None and os.path.isfile(outs[0]):
                page.load_file(outs[0])

        outs.extend(self.save_clips(then=open_short))

    @Slot()
    def to_timeline(self) -> None:
        picked = self.chosen() or self.found
        shell = self.shell()
        if not picked or shell is None:
            return
        page: Any = shell.show_page(ToolId.TIMELINE_EDITOR)
        take = getattr(page, "take_clips", None)
        if callable(take):
            take(self.src_var.get().strip(), [(h.start, h.end) for h in picked])
