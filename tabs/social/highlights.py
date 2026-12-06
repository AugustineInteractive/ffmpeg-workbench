"""
tabs/social/highlights.py - Auto Highlights: the liveliest moments of a
long video found (core/ops/highlights.py), listed best first with why they
were picked, watched here, and then saved as clips, made into a short, or
put on the Timeline Editor.
"""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from core import ffmpeg as ff
from core.i18n import Labels, t, t_or
from core.queue_manager import TaskContext
from core.scaling import px
from core.tools import ToolId
from tabs import common
from tabs.base_tab import BaseTab
from tabs.kit.contracts import AcceptsFiles, TakesClips
from tabs.kit.tktyped import linked_scrollbar
from tabs.kit.vision_gate import with_vision
from tabs.widgets import FileRow, FlowBar, FramePreview, open_folder_button, scroll_body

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


class AutoHighlightsTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.src_var = tk.StringVar()
        self.found: list[Highlight] = []
        self._loaded = ""
        self._build_ui()

    def _build_ui(self) -> None:
        self.make_header(
            self,
            t_or("tab.auto_highlights", "Auto Highlights"),
            t_or(
                "toolinfo.auto_highlights",
                "Find the best moments of a long video - laughs, cheers, lively talk, action - "
                "then save them as clips, make shorts, or edit them on the timeline.",
            ),
            icon="✨",
        )
        body = scroll_body(self)
        FileRow(body, t("common.source_video"), self.src_var, on_change=self._source_changed).pack(
            fill="x", padx=px(20), pady=px(10, 4)
        )
        self._build_options(body)
        self.btn_find = self.make_render_btn(
            body, t_or("highlights.find", "✨  FIND HIGHLIGHTS"), self.find, width=26
        )
        self.btn_find.pack(pady=px(6))
        row = tk.Frame(body)
        row.pack(fill="both", expand=True, padx=px(20), pady=px(4))
        self._build_list(row)
        self.preview = FramePreview(row, 360, 203)
        self.preview.pack(side="left", padx=px(8))
        self._build_actions(body)
        self.console = self.make_console_block(body, height=5)

    def _build_options(self, body: tk.Misc) -> None:
        box = tk.LabelFrame(
            body, text=f" {t_or('highlights.what', 'What to find')} ", padx=px(12), pady=px(8)
        )
        box.pack(fill="x", padx=px(20), pady=px(4))
        self.length_var = tk.IntVar(value=30)
        self.count_var = tk.IntVar(value=8)
        self.form_row(
            box, 0, t_or("highlights.length", "Each clip about (seconds):"),
            tk.Scale(box, variable=self.length_var, from_=5, to=180, orient="horizontal", length=px(260)),
        )  # fmt: skip
        self.form_row(
            box, 1, t_or("highlights.count", "How many:"),
            tk.Scale(box, variable=self.count_var, from_=1, to=30, orient="horizontal", length=px(260)),
        )  # fmt: skip
        self.speech_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            box,
            text=t_or(
                "highlights.sentences",
                "Start and end clips between sentences (uses Auto-Subtitles' speech model, if one is installed)",
            ),
            variable=self.speech_var,
        ).grid(row=2, column=0, columnspan=3, sticky="w")

    def _build_list(self, row: tk.Frame) -> None:
        frame = tk.Frame(row)
        frame.pack(side="left", fill="both", expand=True)
        cols = ("at", "length", "why")
        self.tree = ttk.Treeview(frame, columns=cols, height=10, selectmode="extended")
        self.tree.heading("#0", text="#")
        self.tree.column("#0", width=px(40), stretch=False)
        for col, text, width in (
            ("at", t_or("highlights.at", "From - to"), 150),
            ("length", t_or("highlights.length_col", "Length"), 70),
            ("why", t_or("highlights.why", "Why"), 260),
        ):
            self.tree.heading(col, text=text, anchor="w")
            self.tree.column(col, width=px(width), stretch=col == "why")
        linked_scrollbar(frame, self.tree).pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._chosen())
        self.tree.bind("<Double-Button-1>", lambda _e: self.play())

    def _build_actions(self, body: tk.Misc) -> None:
        bar = FlowBar(body, gap=6)  # wraps where the words are long
        bar.pack(fill="x", padx=px(20), pady=px(6))
        for text, cmd in (
            (t_or("highlights.play", "▶ Watch"), self.play),
            (t_or("highlights.save", "💾 Save the chosen clips"), self.save_clips),
            (t("highlights.reel"), self.make_reel),
            (t_or("highlights.short", "📱 Make a short of it"), self.to_shortifier),
            (t_or("highlights.timeline", "🎬 Put them on the Timeline"), self.to_timeline),
        ):
            bar.add(ttk.Button(bar, text=text, command=cmd))
        bar.add(open_folder_button(bar, self.last_output))

    # ── finding ──────────────────────────────────────────────────────────────

    def _source_changed(self, path: str) -> None:
        if path == self._loaded:  # the same file again (the box and load_file both tell us)
            return
        self._loaded = path
        self.preview.load(path)
        self.found = []
        self.tree.delete(*self.tree.get_children())

    def load_file(self, path: str) -> bool:
        self.src_var.set(path)
        self._source_changed(path)
        return True

    def find(self) -> None:
        if common.check_source(self, self.src_var.get().strip()) is None:
            return
        with_vision(self, self._find_ready)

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
            self.console,
            on_done=lambda rc: self._show(rc, results),
            btn=self.btn_find,
            inputs=[src],
            name="Auto Highlights",
        )

    def _show(self, rc: int, results: list[Highlight]) -> None:
        if rc != 0:
            return
        self.found = results
        self.tree.delete(*self.tree.get_children())
        for i, h in enumerate(results):
            why = ", ".join(REASONS[r] for r in h.reasons) or t_or("highlights.busy", "busy moment")
            self.tree.insert(
                "", "end", iid=str(i), text=str(i + 1),
                values=(f"{ff.format_time(h.start)} - {ff.format_time(h.end)}", f"{h.length:.0f} s", why),
            )  # fmt: skip
        if results:
            self.tree.selection_set("0")
        self.log(
            self.console,
            t_or("highlights.done", "Found {n} highlights.").format(n=len(results)),
        )

    # ── using them ───────────────────────────────────────────────────────────

    def chosen(self) -> list[Highlight]:
        return [self.found[int(i)] for i in self.tree.selection() if int(i) < len(self.found)]

    def _chosen(self) -> None:
        picked = self.chosen()
        if picked:
            self.preview.show(picked[0].start)

    def play(self) -> None:
        picked = self.chosen()
        if picked:
            self.preview.show(picked[0].start)
            self.after(300, lambda: self.preview.play(seconds=picked[0].length, loop=False))

    def _clip_path(self, h: Highlight, n: int) -> str:
        src = self.src_var.get().strip()
        return self.suggest_output(src, f"highlight{n}", ".mp4")

    def save_clips(self, then: Callable[[int], object] | None = None) -> list[str]:
        """Each chosen highlight as its own file, beside the video; their paths."""
        from core.ops import trim

        src = self.src_var.get().strip()
        picked = self.chosen()
        info = ff.try_probe(src)
        if not picked or info is None:
            messagebox.showinfo(
                t_or("tab.auto_highlights", "Auto Highlights"),
                t_or(
                    "highlights.pick_first",
                    "Find the highlights, then choose one or more in the list.",
                ),
                parent=self,
            )
            return []
        outs = [self._clip_path(h, self.found.index(h) + 1) for h in picked]
        steps = [
            trim.encode_cmd(src, h.start, h.end, out, "mp4", "18", has_audio=info.has_audio)
            for h, out in zip(picked, outs, strict=True)
        ]
        done = then if then is not None else self._saved(outs[-1])
        self.run_ffmpeg_steps(
            steps, self.console, on_done=done, btn=None, output=outs[-1], inputs=[src],
            name="Auto Highlights",
        )  # fmt: skip
        return outs

    def make_reel(self) -> None:
        """The chosen highlights (all of them when none is chosen) as one video,
        in the order they happen, each dipping to black at its ends."""
        from core.ops import highlight_reel

        src = self.src_var.get().strip()
        picked = self.chosen() or self.found
        info = ff.try_probe(src)
        if not picked or info is None:
            messagebox.showinfo(
                t_or("tab.auto_highlights", "Auto Highlights"),
                t("highlights.find_them_first"),
                parent=self,
            )
            return
        out = self.confirm_output(self.suggest_output(src, "highlights", ".mp4"), [src])
        if not out:
            return
        spans = [(h.start, h.end) for h in picked]
        cmd, total = highlight_reel.reel_cmd(src, spans, out, has_audio=info.has_audio)
        self.log(
            self.console, t("highlights.making_reel", n=len(picked), total=ff.format_time(total))
        )
        self.run_ffmpeg(
            cmd, self.console, on_done=self._saved(out), duration=total, output=out,
            inputs=[src], name="Auto Highlights",
        )  # fmt: skip

    def _saved(self, last: str) -> Callable[[int], object]:
        return lambda rc: self.show_result(rc, last)

    def to_shortifier(self) -> None:
        picked = self.chosen()[:1]
        if not picked:
            self.save_clips()
            return
        self.tree.selection_set(str(self.found.index(picked[0])))
        outs: list[str] = []

        def open_short(rc: int) -> None:
            shell = self.shell()
            if rc != 0 or shell is None or not outs:
                return
            page = shell.show_page(ToolId.SHORTIFIER)
            if isinstance(page, AcceptsFiles) and os.path.isfile(outs[0]):
                page.load_file(outs[0])

        outs.extend(self.save_clips(then=open_short))

    def to_timeline(self) -> None:
        picked = self.chosen() or self.found
        shell = self.shell()
        if not picked or shell is None:
            return
        page = shell.show_page(ToolId.TIMELINE_EDITOR)
        if isinstance(page, TakesClips):
            page.take_clips(self.src_var.get().strip(), [(h.start, h.end) for h in picked])
