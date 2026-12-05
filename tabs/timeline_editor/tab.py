"""Timeline Editor: the page - its layout (toolbar, restore bar, media bin,
preview, the clip's settings, tracks and output) and the parts that work it:
the session (session.py), the project file (files.py), watching (playback.py)
and every edit (editing.py)."""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, ttk

from core import timeline as tl
from core.i18n import t, t_or
from core.scaling import px
from tabs import common
from tabs.base_tab import CLR, UI_FONT, BaseTab
from tabs.kit.timeline_canvas import TimelineCanvas
from tabs.kit.timeline_inspector import ClipInspector
from tabs.kit.tktyped import linked_scrollbar
from tabs.timeline_editor.editing import Edits
from tabs.timeline_editor.files import ProjectFiles
from tabs.timeline_editor.playback import Playback
from tabs.timeline_editor.session import Session
from tabs.timeline_editor.shared import PREVIEW, SIZES, autosave_path
from tabs.timeline_editor.stills import FrameSaver
from tabs.widgets import FlowBar, output_section, scroll_body


class TimelineEditorTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.session = Session(self, self._replaced)
        self.media: list[str] = []
        self.size_var = tk.StringVar(value="1920x1080")
        self.fps_var = tk.StringVar(value="30")
        self._build_ui()
        self.session.name_lbl = self.name_lbl
        self.session.show_name()
        self.bind("<Destroy>", self._closing, add="+")

    @property
    def project(self) -> tl.Project:
        return self.session.project

    @property
    def unsaved(self) -> bool:
        return self.session.unsaved

    def _replaced(self, project: tl.Project) -> None:
        self.canvas.project = project
        self.canvas.selected = None
        self.edits.refresh()

    def _closing(self, event: tk.Event[tk.Misc]) -> None:
        """The window is closing: keep an unsaved project safe now, not in a moment."""
        if event.widget is self:
            self.session.keep_safe()

    # ── What the app asks of a page ──────────────────────────────────
    def hotkey_actions(self) -> dict[str, Callable[[], object]]:
        """This tool's own hotkeys (tabs/kit/contracts.py HasHotkeys)."""
        e, f = self.edits, self.files
        return {
            "play": self.player.toggle,
            "split": e.split,
            "delete": e.delete,
            "undo": self.session.undo,
            "redo": self.session.redo,
            "add_text": e.add_text,
            "zoom_in": lambda: self.canvas.set_zoom(self.canvas.zoom * 1.4),
            "zoom_out": lambda: self.canvas.set_zoom(self.canvas.zoom / 1.4),
            "new": f.new_project,
            "save": f.save_project,
            "to_main": lambda: e.place_selected("main"),
            "to_overlay": lambda: e.place_selected("overlay"),
            "to_music": lambda: e.place_selected("audio"),
            "frame_back": lambda: self.seek(self.position - 1 / self.project.fps),
            "frame_forward": lambda: self.seek(self.position + 1 / self.project.fps),
            "copy": e.copy,
            "paste": e.paste,
            "duplicate": e.duplicate,
            "ripple_delete": e.ripple_delete,
            "close_gaps": e.close_gaps,
            "detach_audio": e.detach_audio,
            "zoom_fit": e.zoom_fit,
        }

    def load_file(self, path: str) -> bool:
        """A dropped file: into the bin and, the first time, onto the main track."""
        if path.lower().endswith(".ffwtl"):
            self.files.open_project(path)
            return True
        self.edits.add_to_bin(path)
        if not any(c for tr in self.project.tracks for c in tr.clips):
            self.edits.place_later(path, "main")
        return True

    def take_clips(self, src: str, ranges: list[tuple[float, float]]) -> None:
        """Parts of *src* one after another at the end of the main track
        (sent by Auto Highlights; tabs/kit/contracts.py TakesClips)."""
        self.edits.take_clips(src, ranges)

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

    # ── Building ─────────────────────────────────────────────────────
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
        self.files = ProjectFiles(
            self,
            self.session,
            picture=(self.size_var, self.fps_var),
            media=lambda: self.media,
            add_to_bin=lambda path: self.edits.add_to_bin(path),
            say=lambda msg: self.log(self.console, msg),
        )
        self.stills = FrameSaver(
            self,
            project=lambda: self.project,
            playhead=lambda: self.canvas.playhead,
            folder=lambda: self.player.work_folder(),
            say=lambda msg: self.log(self.console, msg),
        )
        self._build_restore_bar()
        self._build_toolbar()
        top = tk.Frame(self)
        top.pack(fill="x", padx=px(10), pady=px(4))
        bin_list = self._build_bin(top)
        self._build_preview(top)
        self.edits = Edits(
            self,
            self.session,
            self.player,
            media=self.media,
            picture=(self.size_var, self.fps_var),
        )
        self.edits.bin = bin_list
        self.edits.time_lbl = self.time_lbl
        inspector_box = tk.LabelFrame(top, text=f"  {t_or('timeline.clip', 'Clip')}  ")
        inspector_box.grid(row=0, column=2, sticky="nsew", padx=px(4))
        # the clip's settings keep their width; the media list gives way
        top.columnconfigure(0, weight=1, minsize=px(208))
        top.columnconfigure(2, minsize=px(320), weight=1)
        self.inspector = ClipInspector(
            scroll_body(inspector_box, height=px(PREVIEW[1])),  # it scrolls
            edit=self.edits.edit_clip,
            here=lambda: self.canvas.playhead,
            form_row=self.form_row,
        )
        self.inspector.pack(fill="both", expand=True)
        self.edits.inspector = self.inspector
        # the output, Render and the log are packed from the bottom first, so a short
        # window takes the room from the tracks (they scroll), never from Render
        self._build_output()
        self._build_tracks()

    def _button(self, bar: tk.Misc, text: str, cmd: Callable[[], object]) -> None:
        tk.Button(bar, text=text, relief="flat", cursor="hand2", command=cmd).pack(
            side="left", padx=px(2)
        )

    def _build_restore_bar(self) -> None:
        """Shown when the last session's timeline wasn't saved: bring it back or let it go."""
        self.restore_bar = tk.Frame(self, bg=CLR["panel"])
        self.files.restore_bar = self.restore_bar
        if not os.path.isfile(autosave_path()):
            return
        self.restore_bar.pack(fill="x", padx=px(10), pady=px(4, 0))
        tk.Label(
            self.restore_bar,
            text=t_or(
                "timeline.restore_q",
                "Your last timeline wasn't saved before the app closed. Bring it back?",
            ),
            bg=CLR["panel"],
        ).pack(side="left", padx=px(8), pady=px(4))
        self._button(self.restore_bar, t_or("timeline.restore", "↺ Restore it"), self.files.restore)
        self._button(
            self.restore_bar, t_or("timeline.discard", "✕ Discard it"), self.files.discard_autosave
        )

    def _build_toolbar(self) -> None:
        # one bar that wraps: long button names (some languages) or a narrow window
        flow = FlowBar(self)
        flow.pack(fill="x", padx=px(10), pady=px(2))
        f = self.files
        for text, cmd in (
            (t_or("timeline.new", "🆕 New"), f.new_project),
            (t_or("timeline.open", "📂 Open…"), f.open_project),
            (t_or("timeline.save", "💾 Save…"), f.save_project),
            (t_or("timeline.undo", "↶ Undo"), self.session.undo),
            (t_or("timeline.redo", "↷ Redo"), self.session.redo),
            (t_or("timeline.zoom_in", "🔍+"), lambda: self.canvas.set_zoom(self.canvas.zoom * 1.4)),
            (
                t_or("timeline.zoom_out", "🔍−"),
                lambda: self.canvas.set_zoom(self.canvas.zoom / 1.4),
            ),
            (t_or("timeline.zoom_fit", "↔ Fit"), lambda: self.edits.zoom_fit()),
            (t_or("timeline.add_text", "T+ Add text"), lambda: self.edits.add_text()),
            (t_or("timeline.split", "✂ Split at playhead"), lambda: self.edits.split()),
            (t_or("timeline.copy", "⧉ Copy"), lambda: self.edits.copy()),
            (t_or("timeline.paste", "📋 Paste"), lambda: self.edits.paste()),
            (t_or("timeline.duplicate", "⧉+ Duplicate"), lambda: self.edits.duplicate()),
            (t_or("timeline.delete", "🗑 Delete"), lambda: self.edits.delete()),
            (
                t_or("timeline.ripple_delete", "🗑⇤ Delete and close the gap"),
                lambda: self.edits.ripple_delete(),
            ),
            (t_or("timeline.close_gaps", "⇤ Close gaps"), lambda: self.edits.close_gaps()),
            (
                t_or("timeline.detach_audio", "🔊↓ Sound to its own clip"),
                lambda: self.edits.detach_audio(),
            ),
            (t("timeline.save_frame"), lambda: self.stills.save()),
        ):
            flow.add(tk.Button(flow, text=text, relief="flat", cursor="hand2", command=cmd))
        self._build_track_menu(flow)
        self._build_picture_bar()

    def _build_track_menu(self, flow: FlowBar) -> None:
        tracks = tk.Menubutton(
            flow, text=t_or("timeline.add_track", "+ Track ▾"), relief="flat", cursor="hand2"
        )
        menu = tk.Menu(tracks, tearoff=False)
        for kind, label in (
            (
                "overlay",
                t_or("timeline.track_overlay", "Overlay track (pictures and clips on top)"),
            ),
            ("text", t_or("timeline.track_text", "Text track")),
            ("audio", t_or("timeline.track_music", "Music track")),
        ):
            menu.add_command(label=label, command=lambda k=kind: self.edits.add_track(k))
        tracks.configure(menu=menu)
        flow.add(tracks)

    def _build_picture_bar(self) -> None:
        """The project's name, its picture size and frame rate."""
        bar = tk.Frame(self)
        bar.pack(fill="x", padx=px(14), pady=px(0, 2))
        self.name_lbl = tk.Label(bar, text="", fg=CLR["fgdim"])
        self.name_lbl.pack(side="right", padx=px(6))
        tk.Label(bar, text=t_or("timeline.picture", "Picture:")).pack(side="left", padx=px(0, 4))
        size = ttk.Combobox(
            bar, textvariable=self.size_var, values=list(SIZES), state="readonly", width=10
        )
        size.pack(side="left")
        size.bind("<<ComboboxSelected>>", lambda _e: self.edits.format_changed())
        fps = ttk.Combobox(
            bar,
            textvariable=self.fps_var,
            values=["24", "25", "30", "50", "60"],
            state="readonly",
            width=4,
        )
        fps.pack(side="left", padx=px(4))
        fps.bind("<<ComboboxSelected>>", lambda _e: self.edits.format_changed())
        tk.Label(bar, text="fps").pack(side="left")

    def _build_bin(self, top: tk.Frame) -> tk.Listbox:
        box = tk.LabelFrame(top, text=f"  {t_or('timeline.media', 'Media')}  ")
        box.grid(row=0, column=0, sticky="nsew", padx=px(4))
        bin_list = tk.Listbox(box, width=18, height=7, exportselection=False)  # it scrolls
        bin_list.pack(fill="both", expand=True, padx=px(4), pady=px(4))
        bin_list.bind("<Double-Button-1>", lambda _e: self.edits.place_selected("main"))
        add = tk.Frame(box)
        add.pack(fill="x")
        self._button(
            add, t_or("timeline.add_media", "+ Add media…"), lambda: self.edits.add_media()
        )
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
            self._button(row, text, lambda k=kind: self.edits.place_selected(k))
        return bin_list

    def _build_preview(self, top: tk.Frame) -> None:
        box = tk.Frame(top)
        box.grid(row=0, column=1, sticky="n", padx=px(6))
        w, h = PREVIEW
        screen = tk.Canvas(box, width=px(w), height=px(h), bg="#000000", highlightthickness=0)
        screen.pack()
        bar = tk.Frame(box)
        bar.pack(fill="x", pady=px(2))
        play_btn = tk.Button(
            bar,
            text=t_or("preview.play_live", "▶ Play"),
            relief="flat",
            command=lambda: self.player.toggle(),
        )
        play_btn.pack(side="left")
        self.player = Playback(self, screen, play_btn, lambda: self.project)
        self._button(bar, "⏮", lambda: self.canvas.set_playhead(0.0))
        self.time_lbl = tk.Label(bar, text="0:00.0", font=(UI_FONT, 10), fg=CLR["fgdim"])
        self.time_lbl.pack(side="left", padx=px(8))
        screen.bind("<Unmap>", lambda _e: self.player.stop())

    def _build_tracks(self) -> None:
        frame = tk.Frame(self)
        frame.pack(fill="both", expand=True, padx=px(10), pady=px(4))
        self.canvas = TimelineCanvas(
            frame,
            self.project,
            changed=self.edits.canvas_changed,
            before_edit=self.session.snapshot,
            colours={k: CLR[k] for k in ("bg", "panel", "fg", "fgdim", "border")},
        )
        self.edits.canvas = self.player.canvas = self.canvas
        xbar = linked_scrollbar(frame, self.canvas, "horizontal")
        ybar = linked_scrollbar(frame, self.canvas)
        ybar.pack(side="right", fill="y")
        self.canvas.pack(fill="both", expand=True)
        xbar.pack(fill="x")

    def _build_output(self) -> None:
        """Packed from the bottom up: the log, Render above it, the output above that."""
        self.console = self.make_console_block(self, height=3, side="bottom")
        self.btn_render = self.make_render_btn(
            self, t_or("timeline.render", "🎬  RENDER TIMELINE"), self.render
        )
        self.btn_render.pack(side="bottom", pady=px(6))
        self.encoder, self.out_row = output_section(
            self,
            t("common.output_file"),
            ("h264", "hevc", "av1", "vp9", "prores"),
            suggest=self._suggest,
        )
        out_box = self.out_row.master
        if isinstance(out_box, tk.Frame):
            out_box.pack_configure(side="bottom", padx=px(10))

    # ── Rendering ────────────────────────────────────────────────────
    def _suggest(self) -> str:
        first = next((c.path for tr in self.project.tracks for c in tr.clips if c.path), "")
        return self.suggest_output(first, "timeline", ".mp4") if first else ""

    def render_cmd(self, out: str) -> tuple[list[str], float]:
        """The export: every track, the whole length, encoded as chosen."""
        container = common.container_of(out)
        venc = self.encoder.video_encode(container)
        return tl.export_cmd(self.project, out, venc, container, self.player.work_folder())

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
        self.player.stop()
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
