"""Timeline Editor: the page's layout - toolbar, restore bar, media bin, preview, tracks
and output."""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from core.i18n import t, t_or
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.kit.timeline_canvas import TimelineCanvas
from tabs.kit.timeline_inspector import ClipInspector
from tabs.kit.tktyped import linked_scrollbar
from tabs.timeline_editor.files import FilesPart
from tabs.timeline_editor.shared import PREVIEW, SIZES, autosave_path
from tabs.widgets import FlowBar, output_section, scroll_body


class LayoutPart(FilesPart):
    """Timeline Editor: the page's layout - toolbar, restore bar, media bin, preview, tracks"""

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
        self._build_restore_bar()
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
            scroll_body(inspector_box, height=px(PREVIEW[1])),  # it scrolls
            edit=self.edit_clip,
            here=lambda: self.canvas.playhead,
            form_row=self.form_row,
        )
        self.inspector.pack(fill="both", expand=True)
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
        self._button(self.restore_bar, t_or("timeline.restore", "↺ Restore it"), self.restore)
        self._button(
            self.restore_bar, t_or("timeline.discard", "✕ Discard it"), self.discard_autosave
        )

    def _build_toolbar(self) -> None:
        # one bar that wraps: long button names (some languages) or a narrow window
        flow = FlowBar(self)
        flow.pack(fill="x", padx=px(10), pady=px(2))
        for text, cmd in (
            (t_or("timeline.new", "🆕 New"), self.new_project),
            (t_or("timeline.open", "📂 Open…"), self.open_project),
            (t_or("timeline.save", "💾 Save…"), self.save_project),
            (t_or("timeline.undo", "↶ Undo"), self.undo),
            (t_or("timeline.redo", "↷ Redo"), self.redo),
            (t_or("timeline.zoom_in", "🔍+"), lambda: self.canvas.set_zoom(self.canvas.zoom * 1.4)),
            (
                t_or("timeline.zoom_out", "🔍−"),
                lambda: self.canvas.set_zoom(self.canvas.zoom / 1.4),
            ),
            (t_or("timeline.zoom_fit", "↔ Fit"), self.zoom_fit),
            (t_or("timeline.add_text", "T+ Add text"), self.add_text),
            (t_or("timeline.split", "✂ Split at playhead"), self.split),
            (t_or("timeline.copy", "⧉ Copy"), self.copy),
            (t_or("timeline.paste", "📋 Paste"), self.paste),
            (t_or("timeline.duplicate", "⧉+ Duplicate"), self.duplicate),
            (t_or("timeline.delete", "🗑 Delete"), self.delete),
            (t_or("timeline.ripple_delete", "🗑⇤ Delete and close the gap"), self.ripple_delete),
            (t_or("timeline.close_gaps", "⇤ Close gaps"), self.close_gaps),
            (t_or("timeline.detach_audio", "🔊↓ Sound to its own clip"), self.detach_audio),
        ):
            flow.add(tk.Button(flow, text=text, relief="flat", cursor="hand2", command=cmd))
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
            menu.add_command(label=label, command=lambda k=kind: self.add_track(k))
        tracks.configure(menu=menu)
        flow.add(tracks)
        bar = tk.Frame(self)
        bar.pack(fill="x", padx=px(14), pady=px(0, 2))
        self.name_lbl = tk.Label(bar, text="", fg=CLR["fgdim"])
        self.name_lbl.pack(side="right", padx=px(6))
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
        self.bin = tk.Listbox(box, width=18, height=7, exportselection=False)  # it scrolls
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
