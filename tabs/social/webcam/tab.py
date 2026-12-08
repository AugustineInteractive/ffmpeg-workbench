"""
tabs/social/webcam/ - Webcam Studio: record yourself (and take photos)
from a camera, live, with layers - each a camera, a video or a picture -
their looks, effects, face stickers, beauty, face replacing, background
cut-out and scene-matched lighting, a title and logo, a teleprompter, and a
voice changer.  Reaction mode plays a video full screen while you react.

The layers are a stack beside the preview (layers.py), the one in front at
the top; the settings tabs under it edit the layer chosen there (or clicked
in the preview).  Recordings are editable by default: the camera and
microphone are kept as they came, and the look can still be changed before
the video is saved.  The work is core/webcam/ (the stack itself is
core/webcam/stack.py); the settings panels are tabs/kit/webcam_*.py.  The
page (tab.py) shows the studio; recording is takes.py's, photos shots.py's.
"""

from __future__ import annotations

import os
import time
import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING, Any

from core import paths, tasks
from core.i18n import Labels, t, t_or
from core.scaling import px
from core.webcam import stack as st
from tabs.base_tab import CLR, UI_FONT, BaseTab
from tabs.kit.tktyped import current_tab, tab_names
from tabs.kit.vision_gate import with_vision
from tabs.kit.webcam_layer import LayerEditor
from tabs.kit.webcam_panels import (
    CANVASES,
    LAYOUTS,
    OverlayPanel,
    PhotoPanel,
    SoundPanel,
    SourcePanel,
    canvas_tab,
)
from tabs.social.webcam.clicks import PreviewClicks
from tabs.social.webcam.layers import LayerActions, LayerList, editing
from tabs.social.webcam.shots import PREVIEW, LivePreview, Shots
from tabs.social.webcam.takes import Output, Takes, TakeWidgets
from tabs.social.webcam.timer import RecordTimer
from tabs.widgets import output_section, scroll_body

if TYPE_CHECKING:
    from core.webcam.compose import Scene
    from core.webcam.studio import Studio

MODES = Labels(
    "webcam.mode",
    {
        "editable": "Editable - change the look after recording (smooth at any setting)",
        "instant": "Instant - save exactly what the preview shows",
    },
)


class WebcamStudioTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.studio: Studio | None = None
        self.stack = st.Stack()  # bottom first; layer 1 a camera, layer 2 nothing (hidden)
        self.cameras: list[Any] = []
        self._build_ui()
        out = Output(self.out_row, self.encoder, self.console, self._suggest)
        self.takes = Takes(
            self,
            studio=lambda: self.studio,
            sound=self.sound,
            stack=self.stack,
            widgets=TakeWidgets(
                self.btn_record, self.btn_save, self.take_bar, self.take_lbl, self.record_timer
            ),
            out=out,
            look=(self.mode, self.scene, self.sources_changed),
        )
        self.shots = Shots(
            self,
            studio=lambda: self.studio,
            photos=self.photos,
            sound=self.sound,
            show=(self.screen, self.state_lbl),
            out=out,
        )
        self.live = LivePreview(
            self,
            lambda: self.studio,
            (self.screen, self.state_lbl),
            self.overlays,
            lambda: (self.takes.recording is not None, self.takes.record_started),
        )
        self.live.outlined = lambda: self.stack.chosen
        self.clicks = PreviewClicks(
            self.screen,
            self.stack,
            studio=lambda: self.studio,
            live=lambda: self.live,
            picture_size=self._picture_size,
            act=(self.select, self._face_chosen),
            say=lambda text: self.state_lbl.config(text=text),
        )
        self.bind("<Map>", lambda e: self._shown() if e.widget is self else None)
        self.bind("<Unmap>", lambda e: self._hidden() if e.widget is self else None)

    # ── building ─────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        self.make_header(
            self,
            t_or("tab.webcam_studio", "Webcam Studio"),
            t_or(
                "toolinfo.webcam_studio",
                "Record yourself with live effects, face stickers that follow you, background removal, "
                "a voice changer and videos to play along with - or react to a video full screen.",
            ),
            icon="📷",
        )
        body = scroll_body(self)
        top = tk.Frame(body)
        top.pack(fill="x", padx=px(10), pady=px(4))
        self._build_preview(top)
        side = tk.Frame(top)
        side.pack(side="left", fill="both", expand=True, padx=px(10, 0))
        self._build_layers(side)
        self._build_controls(side)
        self._build_take_bar(side)
        settings = tk.Frame(body)
        settings.pack(fill="x", padx=px(10), pady=px(4))
        self._build_settings(settings)
        self.encoder, self.out_row = output_section(
            body, t("common.output_file"), ("h264", "hevc", "av1", "vp9"), suggest=self._suggest
        )
        self.console = self.make_console_block(body, height=3)

    def _build_preview(self, left: tk.Frame) -> None:
        w, h = PREVIEW
        self.screen = tk.Canvas(left, width=px(w), height=px(h), bg="#000000", highlightthickness=0)
        self.screen.pack(side="left", anchor="n")
        self.screen_text = self.screen.create_text(
            px(w) // 2, px(h) // 2, fill="#888888", font=(UI_FONT, 11),
            text=t_or("webcam.starting", "Webcam Studio starts when you open it…"),
        )  # fmt: skip

    def _build_layers(self, side: tk.Frame) -> None:
        actions = LayerActions(
            self.select, self.move, self.toggle, self.remove_layer, self.add_layer
        )
        self.layer_list = LayerList(side, self.stack, actions)
        self.layer_list.pack(fill="x")
        self.layout_var = tk.StringVar(value=LAYOUTS["corner"])
        layout = ttk.Combobox(
            self.layer_list.under,
            textvariable=self.layout_var,
            values=list(LAYOUTS.values()),
            state="readonly",
            width=34,
        )
        layout.bind("<<ComboboxSelected>>", lambda _e: self.apply_layout())
        tk.Label(self.layer_list.under, text=t_or("webcam.layout_label", "Layout:")).pack(
            side="left"
        )
        layout.pack(side="left", padx=px(4, 0))
        from core.webcam.names import LAYOUTS as SPOTS

        self.stack.lay_out(SPOTS["corner"])  # as the layout shown says

    def _build_controls(self, left: tk.Frame) -> None:
        bar = tk.Frame(left)
        bar.pack(fill="x", pady=px(6, 0))
        buttons = tk.Frame(bar)
        buttons.pack(anchor="w")
        self.btn_record = tk.Button(
            buttons,
            text=t_or("webcam.record", "● Record"),
            fg="#E53935",
            font=(UI_FONT, 11, "bold"),
            relief="flat",
            command=lambda: self.takes.toggle_record(),
        )
        self.btn_record.pack(side="left")
        for text, act in (
            (t_or("webcam.photo", "📷 Photo"), lambda: self.shots.photo()),
            (t_or("webcam.react", "🎬 React full screen"), lambda: self.takes.react()),
        ):
            tk.Button(buttons, text=text, relief="flat", font=(UI_FONT, 11), command=act).pack(
                side="left", padx=px(6, 0)
            )
        self.record_timer = RecordTimer(bar)
        self.state_lbl = tk.Label(bar, text="", fg=CLR["fgdim"], font=(UI_FONT, 9), anchor="w")
        self.state_lbl.pack(anchor="w", pady=px(2, 0))
        self.mode_var = tk.StringVar(value=MODES["editable"])
        for label in MODES.values():  # the whole sentence shows (a drop-down cut it off)
            tk.Radiobutton(
                left, text=label, value=label, variable=self.mode_var, anchor="w",
                justify="left", wraplength=px(420),
            ).pack(anchor="w", fill="x", pady=px(2, 0))  # fmt: skip

    def _build_take_bar(self, left: tk.Frame) -> None:
        self.take_bar = tk.LabelFrame(
            left, text=f" {t_or('webcam.take', 'Your recording')} ", padx=px(8), pady=px(4)
        )
        self.take_lbl = tk.Label(
            self.take_bar, text="", anchor="w", justify="left", wraplength=px(560)
        )
        self.take_lbl.pack(anchor="w")
        row = tk.Frame(self.take_bar)
        row.pack(anchor="w", pady=px(4))
        self.btn_save = tk.Button(
            row,
            text=t_or("webcam.save_take", "💾 Save the video"),
            font=(UI_FONT, 10, "bold"),
            relief="flat",
            command=lambda: self.takes.save_take(),
        )
        self.btn_save.pack(side="left")
        tk.Button(
            row,
            text=t_or("webcam.discard_take", "🗑 Discard and go live again"),
            relief="flat",
            command=lambda: self.takes.discard_take(),
        ).pack(side="left", padx=px(6))

    def _build_settings(self, right: tk.Frame) -> None:
        self.editing = tk.Label(right, text="", anchor="w", font=(UI_FONT, 10, "bold"))
        self.editing.pack(fill="x")
        self.notebook = notebook = ttk.Notebook(right)
        notebook.pack(fill="both", expand=True, pady=px(4))
        self.source_panel = SourcePanel(notebook, self._source_changed)
        notebook.add(self.source_panel, text=t("webcam.tab_source"))
        self.editor = LayerEditor(notebook, self._layer_changed, lambda: self.clicks.pick_face())
        self._layer_tabs = len(tab_names(notebook))
        self.canvas_var = tk.StringVar(value=CANVASES["1280x720"])
        self.fps_var = tk.StringVar(value="30")
        canvas_tab(notebook, (self.canvas_var, self.fps_var), self.changed)
        self.overlays = OverlayPanel(notebook, self.changed)
        notebook.add(self.overlays, text=t_or("webcam.tab_overlays", "Title & logo"))
        self.sound = SoundPanel(notebook, lambda: self.shots.try_voice())
        notebook.add(self.sound, text=t_or("webcam.tab_sound", "Sound"))
        self.photos = PhotoPanel(notebook)
        notebook.add(self.photos, text=t_or("webcam.tab_photo", "Photo"))
        notebook.bind("<<NotebookTabChanged>>", lambda _e: self._say_editing())
        self.show_chosen()

    # ── showing and hiding ───────────────────────────────────────────────────

    def _shown(self) -> None:
        with_vision(self, self._start)

    def _start(self) -> None:
        from core.webcam.studio import Studio

        if self.studio is None:
            self.studio = Studio((px(PREVIEW[0]), px(PREVIEW[1])))
            tasks.submit(_find_devices, on_done=self._devices_found, name="WebcamDevices")
        self.changed()
        self.studio.start()
        self.live.poll()

    def _hidden(self) -> None:
        if self.takes.recording is None and self.takes.reaction is None and self.studio is not None:
            self.studio.stop()

    def on_app_closing(self) -> None:
        if self.studio is not None:
            self.studio.stop()

    def _devices_found(self, found: tuple[list[Any], list[tuple[str, str]]]) -> None:
        cameras, mics = found
        self.cameras = cameras
        names = [c.label for c in cameras]
        for layer in self.stack.layers:  # a camera layer with no (known) camera: the first one
            if cameras and layer.source.camera not in names:
                layer.source = st.with_source(layer, camera=names[0])
        self.source_panel.set_cameras(cameras)
        self.sound.set_mics(mics)
        if not cameras and any(layer.source.kind == "camera" for layer in self.stack.layers):
            self.log(
                self.console,
                t_or(
                    "webcam.no_cameras",
                    "No camera found - choose a video or a picture for a layer instead.",
                ),
            )
        self.sources_changed()

    # ── the layers ───────────────────────────────────────────────────────────

    def select(self, key: int) -> None:
        """Choose the layer the settings tabs edit."""
        self.stack.select(key)
        self.show_chosen()

    def show_chosen(self) -> None:
        """The chosen layer's settings in the tabs, the stack and the line above them."""
        layer = self.stack.selected
        self.source_panel.show(layer.source)
        self.editor.load(layer.look)
        self._refresh()

    def _refresh(self) -> None:
        self.layer_list.cameras = self.cameras
        self.layer_list.refresh()
        self._say_editing()

    def _say_editing(self) -> None:
        """Say which layer the tabs edit (or that a tab is for the whole video)."""
        try:
            tab = current_tab(self.notebook)
        except tk.TclError:  # no tab shown yet
            tab = 0
        whole = tab >= self._layer_tabs
        self.editing.config(text=editing(self.stack, whole), fg=CLR["fgdim" if whole else "fg"])

    def move(self, key: int, step: int) -> None:
        """Move a layer towards the front (+1) or the back (-1): one new scene."""
        if self.stack.move(key, step):
            self._refresh()
            self.changed()

    def toggle(self, key: int) -> None:
        """Hide a shown layer, or show a hidden one."""
        self.stack.toggle(key)
        if key == self.stack.chosen:
            self.editor.load(self.stack.selected.look)
        self._refresh()
        self.changed()

    def add_layer(self) -> None:
        if self.stack.add() is not None:
            self.show_chosen()
            self.changed()

    def remove_layer(self, key: int) -> None:
        if self.stack.remove(key):
            self.show_chosen()
            self.changed()

    def _source_changed(self, choice: st.SourceChoice) -> None:
        self.stack.selected.source = choice
        self._refresh()
        self.changed()

    def sources_changed(self) -> None:
        """Layers' sources changed elsewhere (a take, the camera list): show them."""
        self.source_panel.show(self.stack.selected.source)
        self._refresh()
        self.changed()

    def _layer_changed(self) -> None:
        self.stack.selected.look = self.editor.values()
        self._refresh()
        self.changed()

    def apply_layout(self) -> None:
        from core.webcam.names import LAYOUTS as SPOTS

        self.stack.lay_out(SPOTS[LAYOUTS.code_of(self.layout_var.get(), "corner")])
        self.editor.load(self.stack.selected.look)
        self.changed()

    # ── settings → scene ─────────────────────────────────────────────────────

    def scene(self) -> Scene:
        """Everything chosen, as the studio takes it."""
        w, h = self._picture_size()
        title, logo = self.overlays.title_and_logo()
        canvas = st.Canvas(w, h, int(self.fps_var.get() or 30), title, logo)
        return st.scene_of(self.stack, self.cameras, canvas)

    def changed(self) -> None:
        if self.studio is None:
            return
        try:
            self.studio.set_scene(self.scene())
        except Exception as exc:  # noqa: BLE001 - a half-typed setting must not break the page
            self.state_lbl.config(text=str(exc)[:80])

    def _suggest(self) -> str:
        stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
        return os.path.join(paths.user_videos_dir(), f"webcam_{stamp}.mp4")

    def _face_chosen(self, target: tuple[float, float]) -> None:
        self.editor.face_target = target
        self.editor.flags["replace_face"].set(True)
        self._layer_changed()

    def _picture_size(self) -> tuple[int, int]:
        w, _x, h = CANVASES.code_of(self.canvas_var.get(), "1280x720").partition("x")
        return int(w), int(h)

    # ── recording ────────────────────────────────────────────────────────────

    def mode(self) -> str:
        return MODES.code_of(self.mode_var.get(), "editable")

    def load_file(self, path: str) -> bool:
        """A dropped file: a video or picture for the layer whose row (or Source
        tab) it was dropped on; elsewhere, for the backmost layer not already
        showing a working camera or files."""
        picture = os.path.splitext(path)[1].lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp")
        key = self._layer_under_pointer()
        layer = (
            self.stack.get(key)
            if key is not None
            else self.stack.for_file(path, bool(self.cameras))
        )
        layer.source = st.with_source(layer, kind="picture" if picture else "video", paths=(path,))
        self.select(layer.key)
        self.changed()
        return True

    def _layer_under_pointer(self) -> int | None:
        """The layer whose row (or Source tab) the mouse is over."""
        try:
            widget: tk.Misc | None = self.winfo_containing(*self.winfo_pointerxy())
        except (tk.TclError, KeyError):
            return None
        key = self.layer_list.key_at(widget)
        while key is None and widget is not None:
            if widget is self.source_panel:
                return self.stack.chosen
            widget = widget.master
        return key

    # ── presets and job files: every layer, not only the one shown ──────────

    def step_state(self) -> dict[str, object]:
        return {"layers": self.stack.state()}

    def set_step_state(self, state: dict[str, Any]) -> None:
        saved = state.get("layers")
        if not isinstance(saved, dict):
            return
        restored = st.Stack.from_state(saved)  # pyright: ignore[reportUnknownArgumentType]
        self.stack.layers[:] = restored.layers
        self.stack.chosen = restored.chosen
        self.show_chosen()
        self.changed()


def _find_devices() -> tuple[list[Any], list[tuple[str, str]]]:
    from core import recorder
    from core.webcam import devices

    mics = [m for m in recorder.audio_sources() if not m[0].endswith(".monitor")]
    return devices.cameras(), mics
