"""
tabs/visuals/text_blur/ - Text Blurrer: finds the text laid over a video
(names, handles, captions, phone numbers, logos) and blurs the ones you pick.

Detection (core/ops/text_find.py) starts as soon as a video is chosen.  Each
find is outlined on the preview while it's on screen; click it to blur it,
click again to leave it.  A chosen box can be moved or resized with its
handles, and dragging on an empty part of the picture adds a box by hand for
anything the finder missed.  Rendering reuses Privacy Blur's engine
(core/ops/region_blur.py).

The page is here; the boxes on the preview are picker.py's, the list of
what was found found.py's, the cover cover.py's, removing the letters
removal.py's, how much longer each box stays hidden timing.py's.
"""

from __future__ import annotations

import tkinter as tk
from functools import partial
from tkinter import messagebox, ttk
from typing import Any, ClassVar

from core import ffmpeg as ff
from core import tasks, ui
from core.i18n import t
from core.ops import text_find as tf
from core.ops.region_blur import Region, hidden_graph
from core.ops.shared import RenderJob
from core.queue_manager import TaskContext
from core.scaling import px
from tabs import common, framestep
from tabs.base_tab import CLR, UI_FONT, BaseTab
from tabs.kit.vision_gate import with_vision
from tabs.kit.widgets import ChoiceBox
from tabs.visuals.text_blur.cover import CoverBox
from tabs.visuals.text_blur.found import FoundList
from tabs.visuals.text_blur.items import HIDE_LABELS, PH, PW, Hide, Item
from tabs.visuals.text_blur.picker import BoxPicker
from tabs.visuals.text_blur.removal import Letters
from tabs.visuals.text_blur.timing import TimeMargin
from tabs.widgets import FileRow, FramePreview, output_section, scroll_body


class TextBlurTab(BaseTab):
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

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.src_var = tk.StringVar()
        self._info: ff.MediaInfo | None = None
        self.items: list[Item] = []
        self._search = 0  # bumps with every new search, so a stale one is ignored
        self._build_ui()
        self.letters = Letters(
            source=lambda: self.src_row.path,
            info=lambda: self._info,
            kind=lambda: self.kind.value,
            regions=self._regions,
            duration=self._duration,
            status=self.status,
            found_status=self._status_found,
        )

    # ── Building ──────────────────────────────────────────────────────
    def _build_ui(self) -> None:
        self.make_header(self, t("tab.text_blurrer"), t("text_blur.subtitle"), icon="🔤")
        body = scroll_body(self)
        self.src_row = FileRow(
            body,
            t("common.source_video"),
            self.src_var,
            kind="video",
            on_change=self._source_changed,
        )
        self.src_row.pack(fill="x", padx=px(20), pady=px(10, 4))
        self.status = tk.Label(
            body, text=t("text_blur.choose_a_video"), fg=CLR["fgdim"], font=(UI_FONT, 9), anchor="w"
        )
        self.status.pack(fill="x", padx=px(20))
        top = tk.Frame(body)
        top.pack(fill="x", padx=px(20), pady=px(4))
        self._build_preview(top)
        self.found = FoundList(
            top,
            lambda: self.items,
            changed=lambda: self._changed(),
            go_to=self._go_to,
            find=lambda: self._find(),
            drawn=self.picker.draw,
        )
        self._build_style(body)
        self.encoder, self.out_row = output_section(
            body,
            t("common.output_file"),
            ("h264", "hevc", "av1", "vp9"),
            suggest=lambda: self.suggest_output(self.src_row.path, "blurred"),
        )
        self.btn_render = self.make_render_btn(
            body, t("text_blur.blur_chosen"), self._render, width=22
        )
        self.btn_render.pack(pady=px(8))
        self.console = self.make_console_block(body, height=5)

    def _build_preview(self, top: tk.Frame) -> None:
        left = tk.Frame(top)
        left.pack(side="left", anchor="n")
        self.preview = FramePreview(left, PW, PH)
        self.preview.pack()
        self.pos_var = tk.DoubleVar(value=0)
        self.picker = BoxPicker(
            self.preview,
            self.pos_var,
            lambda: self.items,
            lambda: self.found.shown(),
            lambda: bool(self.result_var.get()),
            lambda: self._changed(),
        )
        self.slider = ttk.Scale(
            left,
            from_=0,
            to=1,
            variable=self.pos_var,
            length=px(PW),
            command=lambda _v: self.preview.show(float(self.pos_var.get())),
        )
        self.slider.pack(fill="x")
        framestep.slider(self.slider, self.preview)
        tk.Label(
            left, text=t("text_blur.click_hint"), fg=CLR["fgdim"], font=(UI_FONT, 8), justify="left"
        ).pack(anchor="w")

    def _build_style(self, body: tk.Frame) -> None:
        box = tk.LabelFrame(body, text=t("text_blur.how_to_hide"), padx=px(8), pady=px(4))
        box.pack(fill="x", padx=px(20), pady=px(6))
        self.kind = ChoiceBox(
            box, {k: HIDE_LABELS[k.value] for k in Hide}, Hide.BLUR, width=40,
            on_change=self._kind_changed,
        )  # fmt: skip
        self.kind.grid(row=0, column=0, sticky="w")
        self.strength_var = tk.DoubleVar(value=0.7)
        self.strength_scale = tk.Scale(
            box, variable=self.strength_var, from_=0.2, to=1.0, resolution=0.05,
            orient="horizontal", length=px(150), label=t("text_blur.strength"),
            command=lambda _v: self._refresh_result(),
        )  # fmt: skip
        self.strength_scale.grid(row=0, column=1, sticky="w", padx=px(10))
        self.margin_var = tk.DoubleVar(value=0.3)
        tk.Scale(
            box, variable=self.margin_var, from_=0.0, to=1.0, resolution=0.05,
            orient="horizontal", length=px(150), label=t("text_blur.margin"),
            command=lambda _v: self._refresh_result(),
        ).grid(row=0, column=2, sticky="w", padx=px(10))  # fmt: skip
        self.timing = TimeMargin(box, self._duration, self._refresh_result)
        self.kind_note = tk.Label(
            box, text="", fg=CLR["fgdim"], font=(UI_FONT, 8), justify="left",
            wraplength=px(560),
        )  # fmt: skip
        self.result_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            box, text=t("text_blur.show_result"), variable=self.result_var,
            command=self._refresh_result,
        ).grid(row=1, column=0, columnspan=3, sticky="w")  # fmt: skip
        self.cover = CoverBox(box, self._refresh_result)

    def _graph(self, regions: list[Region], src: str, out: str) -> str:
        return hidden_graph(regions, *self._size(), self.cover.cover(), src, out)

    # ── Source and finding ────────────────────────────────────────────
    def load_file(self, path: str) -> bool:
        """A dropped video becomes the source."""
        from tabs.kit import dialogs

        if dialogs.kind_of(path) != "video":
            return False
        self.src_var.set(path)
        return True

    def _source_changed(self, path: str) -> None:
        self._info = info = ff.try_probe(path) if path else None
        self.items.clear()
        self.letters.clear()
        self.picker.active = None
        self.found.relist()
        if info is None or not info.has_video:
            self.preview.clear()
            self.status.config(text=t("text_blur.not_a_video"), fg=CLR["red"])
            return
        self.slider.configure(to=max(info.duration, 0.01))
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
        self.status.config(text=t("text_blur.looking", percent=0), fg=CLR["fgdim"])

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
            self.status.config(text=t("text_blur.looking", percent=round(share * 100)))

    def _find_failed(self, search: int, exc: BaseException) -> None:
        if search == self._search:
            self.status.config(text=t("text_blur.find_failed", error=str(exc)), fg=CLR["red"])

    def _found(self, search: int, found: list[tf.Found]) -> None:
        if search != self._search:
            return
        by_hand = [i for i in self.items if i.by_hand]  # boxes drawn by hand survive a new search
        self.items = [
            Item(f.x, f.y, f.w, f.h, f.start, f.end, f.textlike, f.sure) for f in found
        ] + by_hand
        self.picker.active = None
        self._status_found()
        self.found.relist()

    def _status_found(self) -> None:
        found = [it for it in self.items if not it.by_hand]
        sure = sum(1 for it in found if it.sure)
        if not found:
            self.status.config(text=t("text_blur.found_none"), fg=CLR["fgdim"])
        else:
            self.status.config(
                text=t("text_blur.found_n", n=sure, maybe=len(found) - sure), fg=CLR["fg"]
            )

    def _go_to(self, index: int) -> None:
        """Show the frame where item *index* first appears, with its handles."""
        it = self.items[index]
        self.picker.active = index
        at = min(max(it.start + 0.1, 0.0), self._duration())
        self.pos_var.set(at)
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
            if not it.chosen.get():
                continue
            box = self.timing.widen(tf.Found(it.x, it.y, it.w, it.h, it.start, it.end).padded(pad))
            r = Region(box.x, box.y, box.w, box.h, kind.value, strength, box.start, box.end)
            if kind == Hide.FILL:
                r.mask = self.letters.fill_mask(r)
            out.append(r)
        return out

    def _size(self) -> tuple[int, int]:
        return common.even_size(self._info) if self._info and self._info.has_video else (1920, 1080)

    def _kind_changed(self, kind: Hide) -> None:
        if kind == Hide.REMOVE:
            from core import packs

            if packs.state(packs.VISION) == "missing":
                with_vision(self, lambda: None)  # says why it can't
                self.kind.value = Hide.FILL
            else:
                with_vision(self, self._refresh_result)
                return
        self._refresh_result()

    def _refresh_result(self) -> None:
        kind = self.kind.value
        self.strength_scale.config(
            state="normal" if kind in (Hide.BLUR, Hide.PIXELATE) else "disabled"
        )
        note = {Hide.FILL: "text_blur.fill_note", Hide.REMOVE: "text_blur.remove_note"}.get(kind)
        if note:
            self.kind_note.config(text=t(note))
            self.kind_note.grid(row=4, column=0, columnspan=3, sticky="w")
        else:
            self.kind_note.grid_remove()
        if (
            kind == Hide.REMOVE and self.cover.cover_var.get()
        ):  # made frame by frame: nothing on top
            self.cover.cover_var.set(False)
            self.cover.toggled()
        self.cover.cover_check.config(state="disabled" if kind == Hide.REMOVE else "normal")
        if self.result_var.get() and self.letters.missing():
            self.letters.find(self._refresh_result)
        regions = self._regions()
        before = self.preview.make_frame
        if kind == Hide.REMOVE and self.result_var.get() and regions:
            self.letters.patches = self.letters.make_patches(regions)
            self.preview.make_frame = self.letters.removed_frame
            self.preview.set_filter("", keep_time=True)
            self.preview.show(float(self.pos_var.get()))  # what to remove may have changed
        else:
            self.preview.make_frame = None
            if self.result_var.get() and regions:
                self.preview.set_filter(self._graph(regions, "[in]", ""), keep_time=True)
            else:
                self.preview.set_filter("", keep_time=True)
            if before is not None:
                self.preview.show(float(self.pos_var.get()))
        self.picker.draw()

    # ── As a builder step (tabs/builder/step_mode.py) ─────────────────
    def step_state(self) -> dict[str, object]:
        keys = ("x", "y", "w", "h", "start", "end", "textlike", "sure", "by_hand")
        return {
            "items": [
                {**{k: getattr(it, k) for k in keys}, "chosen": it.chosen.get()}
                for it in self.items
            ]
        }

    def set_step_state(self, state: dict[str, Any]) -> None:
        self._search += 1  # a search still running would replace these
        self.items = []
        for d in state.get("items", []):
            it = Item(
                d["x"],
                d["y"],
                d["w"],
                d["h"],
                d["start"],
                d["end"],
                d["textlike"],
                d["sure"],
                d["by_hand"],
            )
            it.chosen.set(bool(d.get("chosen")))
            self.items.append(it)
        self.picker.active = None
        sure = sum(1 for it in self.items if it.sure and not it.by_hand)
        self.status.config(
            text=t("text_blur.found_n", n=sure, maybe=len(self.items) - sure), fg=CLR["fg"]
        )
        self._changed()

    # ── Render ────────────────────────────────────────────────────────
    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        regions = self._regions()
        if not regions:
            messagebox.showwarning(t("common.warning"), t("text_blur.nothing_chosen"), parent=self)
            return
        cover = self.cover.cover()
        if self.cover.cover_var.get() and not cover.wanted:
            messagebox.showwarning(t("common.warning"), t("text_blur.cover_missing"), parent=self)
            return
        if self.letters.missing():
            self.letters.find(self._render)  # then here again, with them
            return
        suffix = "cleaned" if self.letters.removing() else "blurred"
        out = common.output_for(self, self.out_row, src, suffix)
        if not out:
            return
        if self.kind.value == Hide.REMOVE:
            with_vision(self, partial(self._render_removed, src, out, regions))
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
            console=self.console,
            btn=self.btn_render,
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
            self.console,
            on_done=lambda rc: self.show_result(rc, out),
            btn=self.btn_render,
            output=out,
            inputs=[src],
            name="Text Blurrer",
        )
