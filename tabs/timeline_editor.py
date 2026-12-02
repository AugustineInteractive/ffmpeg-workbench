"""
tabs/timeline_editor.py - the Timeline Editor: clips, pictures, titles and
music laid out on tracks, previewed at any moment (or played live) and
rendered in one go.

The project and its rendering are core/timeline.py; the tracks are drawn by
tabs/kit/timeline_canvas.py and the chosen clip's settings by
tabs/kit/timeline_inspector.py.
"""

from __future__ import annotations

import base64
import os
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, ttk
from typing import Any

from core import ffmpeg as ff
from core import proc as _proc
from core import tasks
from core import timeline as tl
from core.i18n import t, t_or
from core.scaling import px
from tabs import common
from tabs.base_tab import CLR, UI_FONT, BaseTab
from tabs.kit import dialogs
from tabs.kit.timeline_canvas import TimelineCanvas
from tabs.kit.timeline_inspector import ClipInspector
from tabs.kit.tktyped import draw_image, linked_scrollbar, selected_rows
from tabs.widgets import output_section, scroll_body

SIZES = {
    "1920x1080": (1920, 1080),
    "1080x1920": (1080, 1920),
    "1080x1080": (1080, 1080),
    "1280x720": (1280, 720),
    "3840x2160": (3840, 2160),
}
PREVIEW = (400, 225)
UNDO_STEPS = 100


class TimelineEditorTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.project = tl.Project.new()
        self.path = ""  # where the project was last saved
        self.media: list[str] = []
        self._undo: list[str] = []
        self._redo: list[str] = []
        self._frame_job: str | None = None
        self._play_gen = 0
        self._player: Any = None
        self._photo: tk.PhotoImage | None = None
        self.folder = ""
        self._build_ui()

    # ── building ─────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        self.make_header(
            self,
            t_or("tab.timeline_editor", "Timeline Editor"),
            t_or(
                "timeline.subtitle",
                "Clips, pictures, titles and music on tracks - trim, move, fade, add effects, "
                "then render it all in one go.",
            ),
            icon="🎬",
        )
        self._build_toolbar()
        top = tk.Frame(self)
        top.pack(fill="x", padx=px(10), pady=px(4))
        self._build_bin(top)
        self._build_preview(top)
        inspector_box = tk.LabelFrame(top, text=f"  {t_or('timeline.clip', 'Clip')}  ")
        inspector_box.grid(row=0, column=2, sticky="nsew", padx=px(4))
        # the clip's settings keep their width; the media list gives way
        top.columnconfigure(0, weight=1, minsize=px(208))
        top.columnconfigure(2, minsize=px(320), weight=1)
        self.inspector = ClipInspector(
            scroll_body(inspector_box, height=px(PREVIEW[1] + 40)),
            edit=self.edit_clip,
            here=lambda: self.canvas.playhead,
            form_row=self.form_row,
        )
        self.inspector.pack(fill="both", expand=True)
        self._build_tracks()
        self._build_output()

    def _button(self, bar: tk.Misc, text: str, cmd: Callable[[], object]) -> None:
        tk.Button(bar, text=text, relief="flat", cursor="hand2", command=cmd).pack(
            side="left", padx=px(2)
        )

    def _build_toolbar(self) -> None:
        bar = tk.Frame(self)
        bar.pack(fill="x", padx=px(10), pady=px(2))
        for text, cmd in (
            (t_or("timeline.new", "🆕 New"), self.new_project),
            (t_or("timeline.open", "📂 Open…"), self.open_project),
            (t_or("timeline.save", "💾 Save…"), self.save_project),
            (t_or("timeline.undo", "↶ Undo"), self.undo),
            (t_or("timeline.redo", "↷ Redo"), self.redo),
            (t_or("timeline.add_text", "T+ Add text"), self.add_text),
            (t_or("timeline.split", "✂ Split at playhead"), self.split),
            (t_or("timeline.delete", "🗑 Delete"), self.delete),
            (t_or("timeline.zoom_in", "🔍+"), lambda: self.canvas.set_zoom(self.canvas.zoom * 1.4)),
            (
                t_or("timeline.zoom_out", "🔍−"),
                lambda: self.canvas.set_zoom(self.canvas.zoom / 1.4),
            ),
        ):
            self._button(bar, text, cmd)
        bar = tk.Frame(self)
        bar.pack(fill="x", padx=px(14), pady=px(0, 2))
        tk.Label(bar, text=t_or("timeline.picture", "Picture:")).pack(side="left", padx=px(0, 4))
        self.size_var = tk.StringVar(value="1920x1080")
        size = ttk.Combobox(
            bar, textvariable=self.size_var, values=list(SIZES), state="readonly", width=10
        )
        size.pack(side="left")
        size.bind("<<ComboboxSelected>>", lambda _e: self._format_changed())
        self.fps_var = tk.StringVar(value="30")
        fps = ttk.Combobox(
            bar,
            textvariable=self.fps_var,
            values=["24", "25", "30", "50", "60"],
            state="readonly",
            width=4,
        )
        fps.pack(side="left", padx=px(4))
        fps.bind("<<ComboboxSelected>>", lambda _e: self._format_changed())
        tk.Label(bar, text="fps").pack(side="left")

    def _build_bin(self, top: tk.Frame) -> None:
        box = tk.LabelFrame(top, text=f"  {t_or('timeline.media', 'Media')}  ")
        box.grid(row=0, column=0, sticky="nsew", padx=px(4))
        self.bin = tk.Listbox(box, width=18, height=10, exportselection=False)
        self.bin.pack(fill="both", expand=True, padx=px(4), pady=px(4))
        self.bin.bind("<Double-Button-1>", lambda _e: self.place_selected("main"))
        add = tk.Frame(box)
        add.pack(fill="x")
        self._button(add, t_or("timeline.add_media", "+ Add media…"), self.add_media)
        tk.Label(box, text=t_or("timeline.put_on", "Put on:"), anchor="w").pack(
            fill="x", padx=px(4)
        )
        row = tk.Frame(box)
        row.pack(fill="x", pady=px(0, 2))
        for kind, text in (
            ("main", t_or("timeline.to_main", "Main")),
            ("overlay", t_or("timeline.to_overlay", "Overlay")),
            ("audio", t_or("timeline.to_music", "Music")),
        ):
            self._button(row, text, lambda k=kind: self.place_selected(k))

    def _build_preview(self, top: tk.Frame) -> None:
        box = tk.Frame(top)
        box.grid(row=0, column=1, sticky="n", padx=px(6))
        w, h = PREVIEW
        self.screen = tk.Canvas(box, width=px(w), height=px(h), bg="#000000", highlightthickness=0)
        self.screen.pack()
        bar = tk.Frame(box)
        bar.pack(fill="x", pady=px(2))
        self.play_btn = tk.Button(
            bar, text=t_or("preview.play_live", "▶ Play"), relief="flat", command=self.toggle_play
        )
        self.play_btn.pack(side="left")
        self._button(bar, "⏮", lambda: self.canvas.set_playhead(0.0))
        self.time_lbl = tk.Label(bar, text="0:00.0", font=(UI_FONT, 10), fg=CLR["fgdim"])
        self.time_lbl.pack(side="left", padx=px(8))
        self.screen.bind("<Unmap>", lambda _e: self.stop())

    def _build_tracks(self) -> None:
        frame = tk.Frame(self)
        frame.pack(fill="both", expand=True, padx=px(10), pady=px(4))
        self.canvas = TimelineCanvas(
            frame,
            self.project,
            changed=self._canvas_changed,
            before_edit=self._snapshot,
            colours={k: CLR[k] for k in ("bg", "panel", "fg", "fgdim", "border")},
        )
        xbar = ttk.Scrollbar(frame, orient="horizontal", command=self.canvas.xview)  # pyright: ignore[reportUnknownArgumentType, reportUnknownMemberType]
        self.canvas.configure(xscrollcommand=xbar.set)
        ybar = linked_scrollbar(frame, self.canvas)
        ybar.pack(side="right", fill="y")
        self.canvas.pack(fill="both", expand=True)
        xbar.pack(fill="x")

    def _build_output(self) -> None:
        self.encoder, self.out_row = output_section(
            self,
            t("common.output_file"),
            ("h264", "hevc", "av1", "vp9", "prores"),
            suggest=self._suggest,
        )
        out_box = self.out_row.master
        if isinstance(out_box, tk.Frame):
            out_box.pack_configure(padx=px(10))
        self.btn_render = self.make_render_btn(
            self, t_or("timeline.render", "🎬  RENDER TIMELINE"), self.render
        )
        self.btn_render.pack(pady=px(6))
        self.console = self.make_console_block(self, height=4)

    # ── keys (core/hotkeys.py) ───────────────────────────────────────────────

    def hotkey_actions(self) -> dict[str, Callable[[], object]]:
        """This tool's own hotkeys (tabs/kit/contracts.py HasHotkeys)."""
        return {
            "play": self.toggle_play,
            "split": self.split,
            "delete": self.delete,
            "undo": self.undo,
            "redo": self.redo,
            "add_text": self.add_text,
            "zoom_in": lambda: self.canvas.set_zoom(self.canvas.zoom * 1.4),
            "zoom_out": lambda: self.canvas.set_zoom(self.canvas.zoom / 1.4),
            "new": self.new_project,
            "save": self.save_project,
            "to_main": lambda: self.place_selected("main"),
            "to_overlay": lambda: self.place_selected("overlay"),
            "to_music": lambda: self.place_selected("audio"),
            "frame_back": lambda: self.seek(self.position - 1 / self.project.fps),
            "frame_forward": lambda: self.seek(self.position + 1 / self.project.fps),
        }

    def transport(self) -> TimelineEditorTab:
        """The playhead, for the tool-wide keys (arrows, Ctrl+Left / Right)."""
        return self

    @property
    def position(self) -> float:
        return self.canvas.playhead

    @property
    def duration(self) -> float:
        return self.project.duration

    def seek(self, seconds: float) -> None:
        self.canvas.set_playhead(min(max(0.0, seconds), max(self.project.duration, 0.0)))

    # ── the project ──────────────────────────────────────────────────────────

    def _suggest(self) -> str:
        first = next((c.path for tr in self.project.tracks for c in tr.clips if c.path), "")
        return self.suggest_output(first, "timeline", ".mp4") if first else ""

    def _snapshot(self) -> None:
        """Remember the project as it is (one undo step)."""
        self._undo.append(self.project.to_json())
        del self._undo[:-UNDO_STEPS]
        self._redo.clear()

    def _restore(self, state: str) -> None:
        self.project = tl.Project.from_json(state)
        self.canvas.project = self.project
        self.canvas.selected = None
        self.refresh()

    def undo(self) -> None:
        if self._undo:
            self._redo.append(self.project.to_json())
            self._restore(self._undo.pop())

    def redo(self) -> None:
        if self._redo:
            self._undo.append(self.project.to_json())
            self._restore(self._redo.pop())

    def refresh(self) -> None:
        """Redraw the tracks, the chosen clip's settings and the preview."""
        self.canvas.redraw()
        self._show_selected()
        self.schedule_frame()

    def _show_selected(self) -> None:
        sel = self.canvas.selected
        if sel is None:
            self.inspector.show(None, None)
            return
        try:
            track, clip = self.project.find(sel)
        except KeyError:
            self.inspector.show(None, None)
            return
        self.inspector.show(track, clip)

    def _canvas_changed(self, what: str) -> None:
        self.time_lbl.config(text=_clock(self.canvas.playhead))
        if what == "select":
            self._show_selected()
        if what in ("edit", "playhead", "select"):
            self.schedule_frame()

    def edit_clip(self, change: Callable[[tl.Clip], object]) -> None:
        """Apply *change* to the chosen clip, with an undo step."""
        sel = self.canvas.selected
        if sel is None:
            return
        self._snapshot()
        _track, clip = self.project.find(sel)
        change(clip)
        self.project.sort()
        self.canvas.redraw()
        self.schedule_frame()

    def _format_changed(self) -> None:
        self._snapshot()
        self.project.width, self.project.height = SIZES.get(self.size_var.get(), (1920, 1080))
        self.project.fps = float(self.fps_var.get() or 30)
        self.schedule_frame()

    def new_project(self) -> None:
        if self.project.duration > 0 and not messagebox.askyesno(
            t_or("timeline.new", "🆕 New"),
            t_or("timeline.start_again", "Start a new timeline? Unsaved changes are lost."),
            parent=self,
        ):
            return
        self._snapshot()
        w, h = SIZES.get(self.size_var.get(), (1920, 1080))
        self._restore(tl.Project.new(w, h, float(self.fps_var.get() or 30)).to_json())
        self.path = ""

    def save_project(self) -> None:
        path = dialogs.asksaveasfilename(
            defaultextension=".ffwtl",
            filetypes=[(t_or("timeline.projects", "Timeline projects"), "*.ffwtl")],
            initialfile=os.path.basename(self.path) or "timeline.ffwtl",
        )
        if path:
            self.project.save(path)
            self.path = path
            self.log(self.console, t_or("timeline.saved", "Saved {path}").format(path=path))

    def open_project(self, path: str = "") -> None:
        path = path or dialogs.askopenfilename(
            filetypes=[(t_or("timeline.projects", "Timeline projects"), "*.ffwtl")]
        )
        if not path:
            return
        try:
            project = tl.Project.load(path)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            messagebox.showerror(t("common.error"), str(exc), parent=self)
            return
        self._snapshot()
        self._restore(project.to_json())
        self.path = path
        self.size_var.set(f"{project.width}x{project.height}")
        self.fps_var.set(f"{project.fps:g}")
        missing = project.missing()
        if missing:
            messagebox.showwarning(
                t("common.warning"),
                t_or("timeline.missing", "These files are missing:\n{files}").format(
                    files="\n".join(missing)
                ),
                parent=self,
            )

    # ── media and clips ──────────────────────────────────────────────────────

    def add_media(self) -> None:
        for p in dialogs.askopenfilenames(title=t_or("timeline.add_media", "+ Add media…")):
            self.add_to_bin(p)

    def add_to_bin(self, path: str) -> None:
        if path not in self.media:
            self.media.append(path)
            self.bin.insert("end", os.path.basename(path))
            self.bin.selection_clear(0, "end")
            self.bin.selection_set("end")

    def load_file(self, path: str) -> bool:
        """A dropped file: into the bin and, the first time, onto the main track."""
        if path.lower().endswith(".ffwtl"):
            self.open_project(path)
            return True
        self.add_to_bin(path)
        if not any(c for tr in self.project.tracks for c in tr.clips):
            self.place_later(path, "main")
        return True

    def place_selected(self, kind: str) -> None:
        rows = selected_rows(self.bin)
        if rows:
            self.place_later(self.media[rows[0]], kind)

    def place_later(self, path: str, kind: str) -> None:
        """:meth:`place`, with the file read in the background (never on the UI thread)."""
        tasks.submit(
            lambda: ff.try_probe(path),
            on_done=lambda info: self._probed(path, kind, info),
            name="TimelineProbe",
        )

    def _probed(self, path: str, kind: str, info: ff.MediaInfo | None) -> None:
        if info is None:
            messagebox.showwarning(t("common.warning"), t("common.no_input"), parent=self)
            return
        self.place(path, kind, info)

    def place(self, path: str, kind: str, info: ff.MediaInfo | None = None) -> tl.Clip | None:
        """Put *path* on the first track of *kind*: the end of the main track,
        or at the playhead on an overlay or music track."""
        info = info or ff.try_probe(path)
        if info is None:
            messagebox.showwarning(t("common.warning"), t("common.no_input"), parent=self)
            return None
        track = next((tr for tr in self.project.tracks if tr.kind == kind), None)
        if track is None:
            return None
        start = (
            max((c.end for c in track.clips), default=0.0)
            if kind == "main"
            else self.canvas.playhead
        )
        clip = tl.clip_for(path, info, start, kind="audio" if kind == "audio" else "")
        if kind == "audio" and info.has_video and not info.has_audio:
            return None
        self._snapshot()
        track.clips.append(clip)
        self.project.sort()
        self.canvas.selected = clip.id
        self.refresh()
        return clip

    def take_clips(self, src: str, ranges: list[tuple[float, float]]) -> None:
        """Parts of *src* one after another at the end of the main track
        (sent by Auto Highlights; tabs/kit/contracts.py TakesClips)."""
        tasks.submit(
            lambda: ff.try_probe(src),
            on_done=lambda info: self._add_clips(src, ranges, info),
            name="TimelineProbe",
        )

    def _add_clips(
        self, src: str, ranges: list[tuple[float, float]], info: ff.MediaInfo | None
    ) -> None:
        main = next((tr for tr in self.project.tracks if tr.kind == "main"), None)
        if info is None or main is None or not ranges:
            return
        self.add_to_bin(src)
        self._snapshot()
        at = max((c.end for c in main.clips), default=0.0)
        for a, b in ranges:
            clip = tl.clip_for(src, info, at)
            clip.src_in, clip.src_out = a, b
            main.clips.append(clip)
            at = clip.end
        self.project.sort()
        self.refresh()

    def add_text(self) -> tl.Clip | None:
        track = next((tr for tr in self.project.tracks if tr.kind == "text"), None)
        if track is None:
            return None
        self._snapshot()
        clip = tl.Clip(
            "text", self.canvas.playhead, text=t_or("timeline.your_title", "Your title"), length=3.0
        )
        clip.y = 80.0
        track.clips.append(clip)
        self.project.sort()
        self.canvas.selected = clip.id
        self.refresh()
        return clip

    def split(self) -> None:
        sel = self.canvas.selected
        if sel is None:
            return
        self._snapshot()
        second = self.project.split(sel, self.canvas.playhead)
        if second is None:
            self._undo.pop()
            return
        self.canvas.selected = second.id
        self.refresh()

    def delete(self) -> None:
        sel = self.canvas.selected
        if sel is None:
            return
        self._snapshot()
        self.project.remove(sel)
        self.canvas.selected = None
        self.refresh()

    # ── preview ──────────────────────────────────────────────────────────────

    def _folder(self) -> str:
        if not self.folder or not os.path.isdir(self.folder):
            from core.paths import temp_dir

            self.folder = temp_dir("timeline_")
        return self.folder

    def preview_cmd(self, at: float, seconds: float = 0.05, live: bool = False) -> list[str] | None:
        """FFmpeg showing the project from *at*: one PNG, or raw frames played live."""
        size = (px(PREVIEW[0]), px(PREVIEW[1]))
        return tl.preview_cmd(self.project, at, size, self._folder(), seconds=seconds, live=live)

    def schedule_frame(self) -> None:
        if self._player is not None:
            return
        if self._frame_job is not None:
            self.after_cancel(self._frame_job)
        self._frame_job = self.after(150, self._grab_frame)

    def _grab_frame(self) -> None:
        self._frame_job = None
        cmd = self.preview_cmd(self.canvas.playhead)
        if cmd is None:
            self.screen.delete("all")
            return

        def work() -> bytes:
            r = _proc.run(cmd, timeout=60, text=False)
            return r.stdout if r.returncode == 0 else b""

        tasks.submit(work, on_done=self._show_png, pool="preview", name="TimelineFrame")

    def _show_png(self, png: bytes) -> None:
        if not png or not self.winfo_exists():
            return
        try:
            photo = tk.PhotoImage(master=self, data=base64.b64encode(png).decode("ascii"))
        except tk.TclError:
            return
        self._put(photo)

    def _put(self, photo: tk.PhotoImage) -> None:
        self._photo = photo
        self.screen.delete("all")
        draw_image(self.screen, px(PREVIEW[0]) // 2, px(PREVIEW[1]) // 2, photo)

    def toggle_play(self) -> None:
        if self._player is not None:
            self.stop()
        else:
            self.play()

    def play(self) -> None:
        """Play from the playhead, live, moving the playhead along."""
        start = self.canvas.playhead
        if start >= self.project.duration - 0.05:
            start = 0.0
        cmd = self.preview_cmd(start, seconds=max(0.1, self.project.duration - start), live=True)
        if cmd is None:
            return
        w, h = ff.fit_even(self.project.width, self.project.height, px(PREVIEW[0]), px(PREVIEW[1]))
        self._play_gen += 1
        gen = self._play_gen
        self._player = True
        self.play_btn.config(text=t_or("preview.stop_live", "⏹ Stop"))
        tasks.start_service(lambda: self._stream(gen, cmd, (w, h), start), name="TimelinePlay")

    def _stream(self, gen: int, cmd: list[str], size: tuple[int, int], start: float) -> None:
        from core import ui

        w, h = size
        frame = w * h * 3
        header = f"P6 {w} {h} 255 ".encode("ascii")
        proc = _proc.spawn(cmd, stdout=_proc.PIPE, stderr=_proc.DEVNULL)
        self._player = proc
        n = 0
        while gen == self._play_gen and proc.stdout is not None:
            buf = proc.stdout.read(frame)
            if len(buf) < frame:
                break
            n += 1
            ui.call_soon(self._live_frame, gen, header + buf, start + n / self.project.fps)
        _proc.kill_tree(proc, grace=0.5)
        if gen == self._play_gen:
            ui.call_soon(self._play_ended, gen)

    def _live_frame(self, gen: int, ppm: bytes, at: float) -> None:
        if gen != self._play_gen or not self.winfo_exists():
            return
        try:
            self._put(tk.PhotoImage(master=self, data=ppm, format="ppm"))
        except tk.TclError:
            return
        self.canvas.playhead = at
        self.canvas.delete("playhead")
        self.canvas.set_playhead(at)

    def _play_ended(self, gen: int) -> None:
        if gen == self._play_gen:
            self._player = None
            self.play_btn.config(text=t_or("preview.play_live", "▶ Play"))

    def stop(self) -> None:
        self._play_gen += 1
        player, self._player = self._player, None
        if player is not None and player is not True:
            tasks.submit(lambda: _proc.kill_tree(player, grace=0.5), name="TimelineStop")
        if self.winfo_exists():
            self.play_btn.config(text=t_or("preview.play_live", "▶ Play"))

    # ── export ───────────────────────────────────────────────────────────────

    def render_cmd(self, out: str) -> tuple[list[str], float]:
        """The export: every track, the whole length, encoded as chosen."""
        container = common.container_of(out)
        venc = self.encoder.video_encode(container)
        return tl.export_cmd(self.project, out, venc, container, self._folder())

    def render(self) -> None:
        if self.project.duration <= 0:
            messagebox.showwarning(
                t("common.warning"),
                t_or("timeline.nothing_yet", "Put some clips on the timeline first."),
                parent=self,
            )
            return
        missing = self.project.missing()
        if missing:
            messagebox.showwarning(
                t("common.warning"),
                t_or("timeline.missing", "These files are missing:\n{files}").format(
                    files="\n".join(missing)
                ),
                parent=self,
            )
            return
        sources = sorted({c.path for tr in self.project.tracks for c in tr.clips if c.path})
        out = self.confirm_output(self.out_row.path or self._suggest(), sources, default_ext=".mp4")
        if not out:
            return
        self.out_row.set(out)
        self.stop()
        cmd, duration = self.render_cmd(out)
        self.run_ffmpeg(
            cmd,
            self.console,
            on_done=lambda rc: self.show_result(rc, out),
            btn=self.btn_render,
            duration=duration,
            output=out,
            inputs=sources,
            name="Timeline Editor",
        )


def _clock(seconds: float) -> str:
    m, s = divmod(max(0.0, seconds), 60)
    return f"{int(m)}:{s:04.1f}"
