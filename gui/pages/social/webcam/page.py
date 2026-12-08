"""
gui/pages/social/webcam/ - Webcam Studio: record yourself (and take photos)
from a camera, live, with layers - each a camera, a video or a picture -
their looks, effects, face stickers, beauty, face replacing, background
cut-out and scene-matched lighting, a title and logo, a teleprompter, and a
voice changer.  Reaction mode plays a video full screen while you react.

The layers are a stack beside the preview (layers.py), the one in front at
the top; the settings tabs under it edit the layer chosen there (or clicked
in the preview).  Recordings are editable by default: the camera and
microphone are kept as they came, and the look can still be changed before
the video is saved.  The work is core/webcam/ (the stack itself is
core/webcam/stack.py).
"""

from __future__ import annotations

import os
import time
import unicodedata
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import Property, Signal, Slot

from core import paths, tasks
from core.i18n import Labels, t_or
from core.tools import ToolId
from core.webcam import stack as st
from gui.kit.encoder import EncoderBox
from gui.kit.page import Page, SaveBox, _local_path
from gui.kit.var import StringVar
from gui.kit.vision_gate import with_vision
from gui.pages.social.webcam.editor import LayerEditor
from gui.pages.social.webcam.layers import LayerActions, LayerList, editing
from gui.pages.social.webcam.live import LiveFeed
from gui.pages.social.webcam.panels import (
    CANVAS_FPS,
    CANVASES,
    LAYOUTS,
    OverlayPanel,
    PhotoPanel,
    RecordTimer,
    SoundPanel,
    SourcePanel,
)
from gui.pages.social.webcam.shots import Shots
from gui.pages.social.webcam.takes import Look, Output, Takes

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
#: the settings tabs: the first LAYER_TABS edit the chosen layer, the rest the whole video
TABS = (
    ("webcam.tab_source", "Source"),
    ("webcam.tab_look", "Look"),
    ("webcam.tab_effects", "Effects"),
    ("webcam.tab_face", "Face"),
    ("webcam.tab_background", "Background"),
    ("webcam.tab_position", "Position"),
    ("webcam.tab_canvas", "Size & frame rate"),
    ("webcam.tab_overlays", "Title & logo"),
    ("webcam.tab_sound", "Sound"),
    ("webcam.tab_photo", "Photo"),
)
LAYER_TABS = 6


class WebcamStudioPage(Page):
    TOOL = ToolId.WEBCAM_STUDIO

    changed = Signal()
    flash = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.studio: Studio | None = None
        self.stack = st.Stack()  # bottom first; layer 1 a camera, layer 2 nothing (hidden)
        self.cameras: list[Any] = []
        self._tab = 0
        self._picking = False
        self.layout_var = StringVar(LAYOUTS["corner"])
        self.canvas_var = StringVar(CANVASES["1280x720"])
        self.fps_var = StringVar("30")
        self.mode_var = StringVar(MODES["editable"])
        self.layer_list = LayerList(
            self.stack,
            LayerActions(self.select, self.move, self.toggle, self.remove_layer, self.add_layer),
        )
        self.source_panel = SourcePanel(self._source_changed)
        self.editor = LayerEditor(self._layer_changed, self.pick_face)
        self.overlays = OverlayPanel(self.changed_scene)
        self.sound = SoundPanel(lambda: self.shots.try_voice())
        self.photos = PhotoPanel()
        self.record_timer = RecordTimer()
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9"))
        self.out_row = SaveBox(suggest=self._suggest)
        out = Output(self.out_row, self.encoder, self._suggest)
        self.takes = Takes(
            self,
            studio=lambda: self.studio,
            sound=self.sound,
            stack=self.stack,
            timer=self.record_timer,
            out=out,
            look=Look(self.mode, self.scene, self.sources_changed),
        )
        self.live = LiveFeed(lambda: self.studio, lambda: self.stack.chosen, self._recording)
        self.shots = Shots(
            studio=lambda: self.studio,
            photos=self.photos,
            sound=self.sound,
            out=out,
            show=(self.live.say, self.flash.emit, self.log_line),
        )
        self.layout_var.trace_add("write", lambda *_: self.apply_layout())
        for var in (self.canvas_var, self.fps_var):
            var.trace_add("write", lambda *_: self.changed_scene())
        from core.webcam.names import LAYOUTS as SPOTS

        self.stack.lay_out(SPOTS["corner"])  # as the layout shown says
        self.main_action = self.takes.save_take
        self.show_chosen()

    # what the QML shows ────────────────────────────────────────────────────
    def _g_editing(self) -> str:
        return editing(self.stack, self._tab >= LAYER_TABS)

    def _g_tab(self) -> int:
        return self._tab

    def _s_tab(self, tab: int) -> None:
        if tab != self._tab:
            self._tab = tab
            self.changed.emit()

    def _g_tabs(self) -> list[str]:
        return [t_or(*tab) for tab in TABS]

    def _g_choices(self) -> dict[str, list[str]]:
        return {
            "layouts": list(LAYOUTS.values()),
            "canvases": list(CANVASES.values()),
            "fps": list(CANVAS_FPS),
            "modes": list(MODES.values()),
        }

    def _g_editing_label(self) -> str:
        return "".join(c for c in self._g_editing() if unicodedata.category(c) != "So").replace(
            "  ", " "
        )

    editingText = Property(str, _g_editing, notify=changed)  # type: ignore[assignment]
    editingLabel = Property(str, _g_editing_label, notify=changed)  # type: ignore[assignment]
    tab = Property(int, _g_tab, _s_tab, notify=changed)  # type: ignore[assignment]
    tabNames = Property("QVariantList", _g_tabs, constant=True)  # type: ignore[assignment]
    choices = Property("QVariantMap", _g_choices, constant=True)  # type: ignore[assignment]

    # ── showing and hiding ───────────────────────────────────────────────────

    def on_show(self) -> None:
        with_vision(self._start)

    def _start(self) -> None:
        from core.webcam.studio import Studio

        if self.studio is None:
            self.studio = Studio((640, 360))
            tasks.submit(_find_devices, on_done=self._devices_found, name="WebcamDevices")
        self.changed_scene()
        self.studio.start()
        self.live.start()

    def on_hide(self) -> None:
        if self.takes.recording is None and self.takes.reaction is None and self.studio is not None:
            self.live.stop()
            self.studio.stop()

    def on_app_closing(self) -> None:
        self.live.stop()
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
            self.log_line(
                t_or(
                    "webcam.no_cameras",
                    "No camera found - choose a video or a picture for a layer instead.",
                )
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
        self.changed.emit()

    def move(self, key: int, step: int) -> None:
        """Move a layer towards the front (+1) or the back (-1): one new scene."""
        if self.stack.move(key, step):
            self._refresh()
            self.changed_scene()

    def toggle(self, key: int) -> None:
        """Hide a shown layer, or show a hidden one."""
        self.stack.toggle(key)
        if key == self.stack.chosen:
            self.editor.load(self.stack.selected.look)
        self._refresh()
        self.changed_scene()

    def add_layer(self) -> None:
        if self.stack.add() is not None:
            self.show_chosen()
            self.changed_scene()

    def remove_layer(self, key: int) -> None:
        if self.stack.remove(key):
            self.show_chosen()
            self.changed_scene()

    def _source_changed(self, choice: st.SourceChoice) -> None:
        self.stack.selected.source = choice
        self._refresh()
        self.changed_scene()

    def sources_changed(self) -> None:
        """Layers' sources changed elsewhere (a take, the camera list): show them."""
        self.source_panel.show(self.stack.selected.source)
        self._refresh()
        self.changed_scene()

    def _layer_changed(self) -> None:
        self.stack.selected.look = self.editor.values()
        self._refresh()
        self.changed_scene()

    def apply_layout(self) -> None:
        from core.webcam.names import LAYOUTS as SPOTS

        self.stack.lay_out(SPOTS[LAYOUTS.code_of(self.layout_var.get(), "corner")])
        self.editor.load(self.stack.selected.look)
        self.changed_scene()

    # ── settings → scene ─────────────────────────────────────────────────────

    def scene(self) -> Scene:
        """Everything chosen, as the studio takes it."""
        w, h = self._picture_size()
        title, logo = self.overlays.title_and_logo()
        canvas = st.Canvas(w, h, int(self.fps_var.get() or 30), title, logo)
        return st.scene_of(self.stack, self.cameras, canvas)

    def changed_scene(self) -> None:
        if self.studio is None:
            return
        try:
            self.studio.set_scene(self.scene())
        except Exception as exc:  # noqa: BLE001 - a half-typed setting must not break the page
            self.live.say(str(exc)[:80])

    def _suggest(self) -> str:
        stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
        return os.path.join(paths.user_videos_dir(), f"webcam_{stamp}.mp4")

    def _picture_size(self) -> tuple[int, int]:
        w, _x, h = CANVASES.code_of(self.canvas_var.get(), "1280x720").partition("x")
        return int(w), int(h)

    def _recording(self) -> tuple[bool, float]:
        return self.takes.recording is not None, self.takes.record_started

    # ── clicks on the preview ────────────────────────────────────────────────

    @Slot()
    def pick_face(self) -> None:
        """The next click on the preview is on the face to replace."""
        self._picking = True
        self.live.say(t_or("webcam.click_face", "Click the face to replace in the preview"))

    @Slot(float, float, int, int)
    def previewClicked(self, x: float, y: float, view_w: int, view_h: int) -> None:
        """A click on the preview (*x*, *y* in a view *view_w* x *view_h*): the
        layer in front there is chosen - or, after "Choose the face", the face
        to replace in the chosen layer."""
        px, py = self.live.to_picture(x, y, (view_w, view_h), self._picture_size())
        boxes = self.studio.boxes() if self.studio is not None else {}
        if not self._picking:
            key = st.hit(self.stack, boxes, px, py)
            if key is not None and key != self.stack.chosen:
                self.select(key)
            return
        self._picking = False
        chosen = self.stack.selected
        left, top, right, bottom = boxes.get(chosen.key) or st.estimated_box(chosen.look)
        tx = (px - left) / max(1e-6, right - left)
        ty = (py - top) / max(1e-6, bottom - top)
        self._face_chosen((min(1.0, max(0.0, tx)), min(1.0, max(0.0, ty))))

    def _face_chosen(self, target: tuple[float, float]) -> None:
        self.editor.face_target = target
        self.editor.flags["replace_face"].set(True)
        self._layer_changed()

    # ── recording ────────────────────────────────────────────────────────────

    def mode(self) -> str:
        return MODES.code_of(self.mode_var.get(), "editable")

    @Slot()
    def photo(self) -> None:
        self.shots.photo()

    # ── files dropped ────────────────────────────────────────────────────────

    def load_file(self, path: str) -> bool:
        """A dropped file (not on a layer's row): a video or picture for the
        backmost layer not already showing a working camera or files."""
        layer = self.stack.for_file(path, bool(self.cameras))
        return self.load_into(layer.key, path)

    def load_into(self, key: int, path: str) -> bool:
        """*path* (a video or picture) for the layer *key*, chosen."""
        picture = os.path.splitext(path)[1].lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp")
        layer = self.stack.get(key)
        layer.source = st.with_source(layer, kind="picture" if picture else "video", paths=(path,))
        self.select(layer.key)
        self.changed_scene()
        return True

    @Slot(int, "QVariantList", result=bool)
    def dropOnLayer(self, key: int, urls: Sequence[Any]) -> bool:
        """Files dropped on a layer's row (-1: on the Source tab, the chosen layer)."""
        for url in urls:
            path = _local_path(url)
            if path and os.path.isfile(path):
                return self.load_into(self.stack.chosen if key < 0 else key, path)
        return False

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
        self.changed_scene()


def _find_devices() -> tuple[list[Any], list[tuple[str, str]]]:
    from core import recorder
    from core.webcam import devices

    mics = [m for m in recorder.audio_sources() if not m[0].endswith(".monitor")]
    return devices.cameras(), mics
