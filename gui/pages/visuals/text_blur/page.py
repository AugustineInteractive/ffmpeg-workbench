"""gui/pages/visuals/text_blur/page.py - Text Blurrer: finds the text laid over a
video (names, handles, captions, phone numbers, logos) and blurs the ones you pick.

Detection (core/ops/text_find.py) starts as soon as a video is chosen.  Each
find is outlined on the preview while it's on screen; click it to blur it,
click again to leave it.  A chosen box can be moved or resized with its
handles, and dragging on an empty part of the picture adds a box by hand for
anything the finder missed.  Rendering reuses Privacy Blur's engine
(core/ops/region_blur.py).

The page is here; the boxes on the preview are picker.py's, the list of what
was found found.py's, the cover cover.py's, removing the letters removal.py's,
how much longer each box stays hidden timing.py's.
"""

from __future__ import annotations

from functools import partial
from typing import Any, ClassVar

from PySide6.QtCore import Property, Signal

from core import ffmpeg as ff
from core import filekinds, packs, tasks, ui
from core.i18n import t
from core.ops import text_find as tf
from core.ops.region_blur import Region, hidden_graph
from core.ops.shared import RenderJob
from core.queue_manager import TaskContext
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.preview import Preview
from gui.kit.timeline import TimeRange
from gui.kit.var import BooleanVar, DoubleVar, StringVar
from gui.kit.vision_gate import with_vision
from gui.kit.widgets import ChoiceBox
from gui.pages.visuals.text_blur.cover import CoverBox
from gui.pages.visuals.text_blur.found import FoundList
from gui.pages.visuals.text_blur.items import HIDE_LABELS, Hide, Item
from gui.pages.visuals.text_blur.picker import BoxPicker
from gui.pages.visuals.text_blur.removal import Letters
from gui.pages.visuals.text_blur.timing import TimeMargin

#: how each way of hiding is explained under the choice
NOTES = {Hide.FILL: "text_blur.fill_note", Hide.REMOVE: "text_blur.remove_note"}


class TextBlurPage(Page):
    TOOL = ToolId.TEXT_BLURRER
    #: the names Builder recipes saved these settings under before the list and cover had their own boxes
    RECIPE_KEYS: ClassVar[dict[str, str]] = {
        "found.maybe_var": "maybe_var",
        "cover.cover_alpha_var": "cover_alpha_var",
        "cover.cover_fill_var": "cover_fill_var",
        "cover.cover_image.var": "cover_image.var",
        "cover.cover_kind": "cover_kind",
        "cover.cover_text_var": "cover_text_var",
        "cover.cover_var": "cover_var",
    }

    statusChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self._info: ff.MediaInfo | None = None
        self.items: list[Item] = []
        self._search = 0  # bumps with every new search, so a stale one is ignored
        self._status = (t("text_blur.choose_a_video"), "")
        self.src_row = FileBox(self.src_var, kind="video", on_change=self._source_changed)
        self.preview = Preview()
        self.pos_var = DoubleVar(0)
        self.scrub = TimeRange(
            on_change=lambda _s, _e, at: self.pos_var.set(at), show_handles=False
        )
        self.result_var = BooleanVar(True)
        self.picker = BoxPicker(
            at=lambda: float(self.pos_var.get()),
            size=self._shown_size,
            items=lambda: self.items,
            shown=lambda: self.found.shown(),
            showing_result=lambda: bool(self.result_var.get()),
            changed=lambda: self._changed(),
        )
        self.found = FoundList(
            lambda: self.items,
            changed=lambda: self._changed(),
            go_to=self._go_to,
            find=lambda: self._find(),
            drawn=self.picker.draw,
        )
        self._make_style()
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9"))
        self.out_row = SaveBox(suggest=lambda: self.suggest_output(self.src_row.path, "blurred"))
        self.letters = Letters(
            source=lambda: self.src_row.path,
            info=lambda: self._info,
            kind=lambda: self.kind.value,
            regions=self._regions,
            duration=self._duration,
            status=self._say,
            found_status=self._status_found,
        )
        self.pos_var.trace_add("write", lambda *_: self._moved_to())
        self.main_action = self._render

    def _make_style(self) -> None:
        """How the chosen boxes are hidden."""
        self.kind = ChoiceBox(
            {k: HIDE_LABELS[k.value] for k in Hide}, Hide.BLUR, on_change=self._kind_changed
        )
        self.strength_var = DoubleVar(0.7)
        self.margin_var = DoubleVar(0.3)
        self.timing = TimeMargin(self._duration, self._refresh_result)
        self.cover = CoverBox(self._refresh_result)
        for var in (self.strength_var, self.margin_var, self.result_var):
            var.trace_add("write", lambda *_: self._refresh_result())

    # ── what the QML shows ───────────────────────────────────────────────────
    def _g_status(self) -> str:
        return self._status[0]

    def _g_tone(self) -> str:
        return self._status[1]

    def _g_note(self) -> str:
        note = NOTES.get(self.kind.value)
        return t(note) if note else ""

    def _g_strength_on(self) -> bool:
        return self.kind.value in (Hide.BLUR, Hide.PIXELATE)

    status = Property(str, _g_status, notify=statusChanged)  # type: ignore[assignment]
    statusTone = Property(str, _g_tone, notify=statusChanged)  # type: ignore[assignment]
    kindNote = Property(str, _g_note, notify=statusChanged)  # type: ignore[assignment]
    strengthOn = Property(bool, _g_strength_on, notify=statusChanged)  # type: ignore[assignment]

    def _say(self, text: str, tone: str = "") -> None:
        self._status = (text, tone)
        self.statusChanged.emit()

    def _graph(self, regions: list[Region], src: str, out: str) -> str:
        return hidden_graph(regions, *self._size(), self.cover.cover(), src, out)

    # ── Source and finding ────────────────────────────────────────────
    def load_file(self, path: str) -> bool:
        """A dropped video becomes the source."""
        if filekinds.kind_of(path) != "video":
            return False
        self.src_row.set(path)
        self.src_row.flush()
        return True

    def _source_changed(self, path: str) -> None:
        self._info = info = ff.try_probe(path) if path else None
        self.items.clear()
        self.letters.clear()
        self.picker.active = None
        self.found.relist()
        if info is None or not info.has_video:
            self.preview.clear()
            self._say(t("text_blur.not_a_video"), "bad")
            return
        self.scrub.set_duration(info.duration, info.fps)
        self.pos_var.set(0)
        self.preview.load(path, info.duration, 0.0)
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "blurred"))
        self._find()

    def _find(self) -> None:
        info, src = self._info, self.src_row.path
        if info is None or not src or not info.has_video:
            return
        self._search += 1
        search = self._search
        w, h = info.require_video().display_size
        dur = max(info.duration, 0.1)
        self._say(t("text_blur.looking", percent=0))

        def progress(share: float) -> None:
            ui.call_soon(self._progress, search, share)

        def work() -> list[tf.Found]:
            return tf.find(tf.sample(src, w, h, dur, progress=progress), w, h, dur)

        tasks.submit(
            work,
            on_done=partial(self._found, search),
            on_error=partial(self._find_failed, search),
            name="TextFind",
        )

    def _progress(self, search: int, share: float) -> None:
        if search == self._search:
            self._say(t("text_blur.looking", percent=round(share * 100)))

    def _find_failed(self, search: int, exc: BaseException) -> None:
        if search == self._search:
            self._say(t("text_blur.find_failed", error=str(exc)), "bad")

    def _found(self, search: int, found: list[tf.Found]) -> None:
        if search != self._search:
            return
        by_hand = [i for i in self.items if i.by_hand]  # boxes drawn by hand survive a new search
        self.items[:] = [
            Item(f.x, f.y, f.w, f.h, f.start, f.end, f.textlike, f.sure) for f in found
        ] + by_hand
        self.picker.active = None
        self._status_found()
        self.found.relist()

    def _status_found(self) -> None:
        found = [it for it in self.items if not it.by_hand]
        sure = sum(1 for it in found if it.sure)
        if not found:
            self._say(t("text_blur.found_none"))
        else:
            self._say(t("text_blur.found_n", n=sure, maybe=len(found) - sure), "ok")

    def _go_to(self, index: int) -> None:
        """Show the frame where item *index* first appears, with its handles."""
        it = self.items[index]
        self.picker.active = index
        self.pos_var.set(min(max(it.start + 0.1, 0.0), self._duration()))
        self.picker.draw()

    def _moved_to(self) -> None:
        at = float(self.pos_var.get())
        self.scrub.set_playhead(at)
        self.preview.show(at)
        self.picker.draw()

    def _changed(self) -> None:
        self.found.relist()
        self._refresh_result()

    def _duration(self) -> float:
        return self._info.duration if self._info else 0.0

    # ── The preview ───────────────────────────────────────────────────
    def _regions(self) -> list[Region]:
        """The chosen boxes to hide; for the quick fill, each with its mask once made."""
        kind = self.kind.value
        strength = float(self.strength_var.get())
        pad = float(self.margin_var.get())
        out: list[Region] = []
        for it in self.items:
            if not it.chosen:
                continue
            box = self.timing.widen(tf.Found(it.x, it.y, it.w, it.h, it.start, it.end).padded(pad))
            r = Region(box.x, box.y, box.w, box.h, kind.value, strength, box.start, box.end)
            if kind == Hide.FILL:
                r.mask = self.letters.fill_mask(r)
            out.append(r)
        return out

    def _size(self) -> tuple[int, int]:
        return common.even_size(self._info) if self._info and self._info.has_video else (1920, 1080)

    def _shown_size(self) -> tuple[int, int]:
        info = self._info
        return info.require_video().display_size if info and info.has_video else (1920, 1080)

    def _kind_changed(self, kind: Hide) -> None:
        if kind == Hide.REMOVE:
            if packs.state(packs.VISION) == "missing":
                with_vision(lambda: None)  # says why it can't
                self.kind.value = Hide.FILL
            else:
                with_vision(self._refresh_result)
                return
        self._refresh_result()

    def _refresh_result(self) -> None:
        kind = self.kind.value
        self.statusChanged.emit()  # the note and the strength follow the way chosen
        self.cover.allow(kind != Hide.REMOVE)  # made frame by frame: nothing on top
        if self.result_var.get() and self.letters.missing():
            self.letters.find(self._refresh_result)
        regions = self._regions()
        before = self.preview.make_frame
        at = float(self.pos_var.get())
        if kind == Hide.REMOVE and self.result_var.get() and regions:
            self.letters.patches = self.letters.make_patches(regions)
            self.preview.make_frame = self.letters.removed_frame
            self.preview.set_filter("", keep_time=True)
            self.preview.refresh()  # what to remove may have changed
        else:
            self.preview.make_frame = None
            if self.result_var.get() and regions:
                self.preview.set_filter(self._graph(regions, "[in]", ""), keep_time=True)
            else:
                self.preview.set_filter("", keep_time=True)
            if before is not None:
                self.preview.show(at)
        self.picker.draw()

    # ── As a builder step (gui/builder) ───────────────────────────────
    def step_state(self) -> dict[str, object]:
        keys = ("x", "y", "w", "h", "start", "end", "textlike", "sure", "by_hand", "chosen")
        return {"items": [{k: getattr(it, k) for k in keys} for it in self.items]}

    def set_step_state(self, state: dict[str, Any]) -> None:
        self._search += 1  # a search still running would replace these
        self.items[:] = [
            Item(
                d["x"],
                d["y"],
                d["w"],
                d["h"],
                d["start"],
                d["end"],
                d["textlike"],
                d["sure"],
                d["by_hand"],
                bool(d.get("chosen")),
            )
            for d in state.get("items", [])
        ]
        self.picker.active = None
        sure = sum(1 for it in self.items if it.sure and not it.by_hand)
        self._say(t("text_blur.found_n", n=sure, maybe=len(self.items) - sure), "ok")
        self._changed()

    # ── Render ────────────────────────────────────────────────────────
    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        regions = self._regions()
        if not regions:
            dialogs.showwarning(t("common.warning"), t("text_blur.nothing_chosen"))
            return
        if self.cover.cover_var.get() and not self.cover.cover().wanted:
            dialogs.showwarning(t("common.warning"), t("text_blur.cover_missing"))
            return
        if self.letters.missing():
            self.letters.find(self._render)  # then here again, with them
            return
        suffix = "cleaned" if self.letters.removing() else "blurred"
        out = common.output_for(self, self.out_row, src, suffix)
        if not out:
            return
        if self.kind.value == Hide.REMOVE:
            with_vision(partial(self._render_removed, src, out, regions))
            return
        common.render(
            self,
            RenderJob(
                src=src,
                info=info,
                out=out,
                graph=self._graph(regions, "[0:v]", "[v]"),
                name="Text Blurrer",
            ),
            encoder=self.encoder,
        )

    def _render_removed(self, src: str, out: str, regions: list[Region]) -> None:
        """The best-quality removal: frame by frame, through the queue."""
        from core.vision import frames, textfill

        patches = self.letters.make_patches(regions)
        how = frames.Output.using(self.encoder.video_encode(common.container_of(out)))

        def job(ctx: TaskContext) -> None:
            ctx.log(t("text_blur.removing"))
            clip = frames.open_clip(src)
            filler = textfill.Filler(patches)
            frames.run(
                clip,
                ctx.output(out),
                filler,
                how,
                progress=ctx.progress,
                cancelled=ctx.cancelled,
                workers=textfill.WORKERS,
            )

        self.run_worker(
            job,
            on_done=lambda rc: self.show_result(rc, out),
            output=out,
            inputs=[src],
            name="Text Blurrer",
        )
