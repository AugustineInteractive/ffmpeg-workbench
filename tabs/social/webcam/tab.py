"""
tabs/social/webcam/ - Webcam Studio: record yourself (and take photos)
from a camera, live, with two layers - each a camera, a video or a picture -
their looks, effects, face stickers, beauty, face replacing, background
cut-out and scene-matched lighting, a title and logo, a teleprompter, and a
voice changer.  Reaction mode plays a video full screen while you react.

Recordings are editable by default: the camera and microphone are kept as
they came, and the look can still be changed before the video is saved.
The work is core/webcam/; the settings panels are tabs/kit/webcam_*.py.  The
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
from core.webcam import names
from tabs.base_tab import CLR, UI_FONT, BaseTab
from tabs.kit.vision_gate import with_vision
from tabs.kit.webcam_layer import LayerEditor
from tabs.kit.webcam_panels import (
    CANVASES,
    LAYOUTS,
    OverlayPanel,
    PhotoPanel,
    SoundPanel,
    SourceRow,
)
from tabs.social.webcam.shots import PREVIEW, LivePreview, Shots
from tabs.social.webcam.takes import Output, Takes, TakeWidgets, kinds
from tabs.social.webcam.timer import RecordTimer
from tabs.widgets import output_section, scroll_body

if TYPE_CHECKING:
    from core.webcam.compose import Layer, Scene
    from core.webcam.studio import Studio

MODES = Labels(
    "webcam.mode",
    {
        "editable": "Editable - change the look after recording (smooth at any setting)",
        "instant": "Instant - save exactly what the preview shows",
    },
)
LAYER_NAMES = Labels("webcam.layer", {"0": "Layer 1 (underneath)", "1": "Layer 2 (on top)"})


class WebcamStudioTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.studio: Studio | None = None
        self.layer_values: list[dict[str, Any]] = [
            dict(names.LAYER_DEFAULTS),
            dict(names.LAYER_DEFAULTS),  # its source starts as "Nothing", which hides it
        ]
        self.chosen = 0  # the layer the Look/Effects/Face/... tabs change
        self.restarts = [0, 0]
        self._picking = False
        self._build_ui()
        out = Output(self.out_row, self.encoder, self.console, self._suggest)
        self.takes = Takes(
            self,
            studio=lambda: self.studio,
            sound=self.sound,
            sources=self.source_rows,
            widgets=TakeWidgets(
                self.btn_record, self.btn_save, self.take_bar, self.take_lbl, self.record_timer
            ),
            out=out,
            look=(self.mode, self.scene, self.changed),
            restarts=self.restarts,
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
        self.screen.pack(side="left")
        self.screen.bind("<Button-1>", self._clicked)
        self.screen_text = self.screen.create_text(
            px(w) // 2, px(h) // 2, fill="#888888", font=(UI_FONT, 11),
            text=t_or("webcam.starting", "Webcam Studio starts when you open it…"),
        )  # fmt: skip

    def _build_controls(self, left: tk.Frame) -> None:
        bar = tk.Frame(left)
        bar.pack(fill="x", pady=px(4))
        self.btn_record = tk.Button(
            bar,
            text=t_or("webcam.record", "● Record"),
            fg="#E53935",
            font=(UI_FONT, 11, "bold"),
            relief="flat",
            command=lambda: self.takes.toggle_record(),
        )
        self.btn_record.pack(anchor="w", pady=px(2))
        self.record_timer = RecordTimer(bar)
        tk.Button(
            bar,
            text=t_or("webcam.photo", "📷 Photo"),
            relief="flat",
            font=(UI_FONT, 11),
            command=lambda: self.shots.photo(),
        ).pack(anchor="w", pady=px(2))
        tk.Button(
            bar,
            text=t_or("webcam.react", "🎬 React full screen"),
            relief="flat",
            font=(UI_FONT, 11),
            command=lambda: self.takes.react(),
        ).pack(anchor="w", pady=px(2))
        self.state_lbl = tk.Label(bar, text="", fg=CLR["fgdim"], font=(UI_FONT, 9), anchor="w")
        self.state_lbl.pack(anchor="w", pady=px(6, 0))
        self.mode_var = tk.StringVar(value=MODES["editable"])
        ttk.Combobox(
            left,
            textvariable=self.mode_var,
            values=list(MODES.values()),
            state="readonly",
            width=40,
        ).pack(anchor="w", pady=px(6, 0))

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
        pick = tk.Frame(right)
        pick.pack(fill="x")
        tk.Label(pick, text=t_or("webcam.settings_for", "Look, effects and face for:")).pack(
            side="left"
        )
        self.layer_var = tk.StringVar(value=LAYER_NAMES["0"])
        chooser = ttk.Combobox(
            pick,
            textvariable=self.layer_var,
            values=list(LAYER_NAMES.values()),
            state="readonly",
            width=22,
        )
        chooser.pack(side="left", padx=px(4))
        chooser.bind("<<ComboboxSelected>>", lambda _e: self._layer_chosen())
        tk.Button(
            pick, text=t_or("webcam.swap", "⇅ Swap layers"), relief="flat", command=self.swap_layers
        ).pack(side="left")
        notebook = ttk.Notebook(right)
        notebook.pack(fill="both", expand=True, pady=px(4))
        self._build_sources(notebook)
        self.editor = LayerEditor(notebook, self._layer_changed, self._pick_face)
        self.overlays = OverlayPanel(notebook, self.changed)
        notebook.add(self.overlays, text=t_or("webcam.tab_overlays", "Title & logo"))
        self.sound = SoundPanel(notebook, lambda: self.shots.try_voice())
        notebook.add(self.sound, text=t_or("webcam.tab_sound", "Sound"))
        self.photos = PhotoPanel(notebook)
        notebook.add(self.photos, text=t_or("webcam.tab_photo", "Photo"))
        self.editor.load(self.layer_values[0])

    def _build_sources(self, notebook: ttk.Notebook) -> None:
        page = tk.Frame(notebook, padx=px(8), pady=px(6))
        notebook.add(page, text=t_or("webcam.tab_sources", "Sources"))
        self.source_rows = [
            SourceRow(page, t_or("webcam.layer1", "Layer 1 - underneath"), "camera", self.changed),
            SourceRow(page, t_or("webcam.layer2", "Layer 2 - on top"), "off", self.changed),
        ]
        for row in self.source_rows:
            row.pack(fill="x", pady=px(2))
        canvas = tk.Frame(page)
        canvas.pack(fill="x", pady=px(6))
        self.canvas_var = tk.StringVar(value=CANVASES["1280x720"])
        self.fps_var = tk.StringVar(value="30")
        self.layout_var = tk.StringVar(value=LAYOUTS["corner"])
        boxes = (
            (
                t_or("webcam.canvas_label", "Video size:"),
                self.canvas_var,
                list(CANVASES.values()),
                38,
                self.changed,
            ),
            (
                t_or("webcam.fps", "Frames a second:"),
                self.fps_var,
                ["24", "25", "30", "60"],
                5,
                self.changed,
            ),
            (
                t_or("webcam.layout_label", "Layout:"),
                self.layout_var,
                list(LAYOUTS.values()),
                38,
                self.apply_layout,
            ),
        )
        for r, (label, var, values, width, then) in enumerate(boxes):
            combo = ttk.Combobox(
                canvas, textvariable=var, values=values, state="readonly", width=width
            )
            combo.bind("<<ComboboxSelected>>", lambda _e, f=then: f())
            self.form_row(canvas, r, label, combo)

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
        for row in self.source_rows:
            row.set_cameras(cameras)
        self.sound.set_mics(mics)
        if not cameras and self.source_rows[0].code == "camera":
            self.log(
                self.console,
                t_or(
                    "webcam.no_cameras",
                    "No camera found - choose a video or a picture for a layer instead.",
                ),
            )
        self.changed()

    # ── settings → scene ─────────────────────────────────────────────────────

    def _layer_chosen(self) -> None:
        self.layer_values[self.chosen] = self.editor.values()
        self.chosen = int(LAYER_NAMES.code_of(self.layer_var.get(), "0"))
        self.editor.load(self.layer_values[self.chosen])

    def _layer_changed(self) -> None:
        self.layer_values[self.chosen] = self.editor.values()
        self.changed()

    def swap_layers(self) -> None:
        self.layer_values[self.chosen] = self.editor.values()
        self.layer_values.reverse()
        first, second = self.source_rows
        a, b = first.values(), second.values()
        for row, v in ((first, b), (second, a)):
            row.kind.set(next(label for code, label in kinds() if code == v["kind"]))
            row.paths = list(v["paths"])
            row.set_paths(row.paths) if row.paths else None
        self.editor.load(self.layer_values[self.chosen])
        self.changed()

    def apply_layout(self) -> None:
        from core.webcam.names import LAYOUTS as SPOTS

        code = LAYOUTS.code_of(self.layout_var.get(), "corner")
        self.layer_values[self.chosen] = self.editor.values()
        for values, spot in zip(self.layer_values, SPOTS[code], strict=True):
            values.update(x=spot[0], y=spot[1], size=spot[2], height=spot[3], fill=spot[4])
        self.editor.load(self.layer_values[self.chosen])
        self.changed()

    def scene(self) -> Scene:
        """Everything chosen, as the studio takes it."""
        from core.webcam import compose, overlays, sources

        canvas = CANVASES.code_of(self.canvas_var.get(), "1280x720")
        w, _x, h = canvas.partition("x")
        layers: list[Layer] = []
        for i, (row, values) in enumerate(zip(self.source_rows, self.layer_values, strict=True)):
            v = row.values()
            spec = sources.Spec(
                kind=v["kind"] if v["kind"] != "off" else "picture",
                camera=v["camera"], width=v["width"], height=v["height"], fps=v["fps"],
                paths=v["paths"] if v["kind"] in ("video", "picture") else (), loop=v["loop"],
                restart=self.restarts[i],
            )  # fmt: skip
            shown = dict(values, visible=bool(values.get("visible", True)) and v["kind"] != "off")
            layers.append(compose.layer_from(shown, spec))
        o = self.overlays.values()
        title = overlays.Title(
            o["text"],
            o["font"],
            o["size"],
            o["colour"],
            "#000000" if o["strip"] else "",
            0.55,
            o["place"],
        )
        logo = overlays.Logo(o["logo"], o["logo_size"], 0.9, o["logo_place"])
        return compose.Scene(
            int(w), int(h), int(self.fps_var.get() or 30), tuple(layers), "#000000", title, logo
        )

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

    def _pick_face(self) -> None:
        self._picking = True
        self.state_lbl.config(
            text=t_or("webcam.click_face", "Click the face to replace in the preview")
        )

    def _clicked(self, e: tk.Event[tk.Misc]) -> None:
        if not self._picking:
            return
        self._picking = False
        v = self.layer_values[self.chosen]
        cx, cy = e.x / px(PREVIEW[0]), e.y / px(PREVIEW[1])
        width, height = float(v["size"]), float(v["height"] or v["size"])
        tx = (cx - (float(v["x"]) - width / 2)) / width
        ty = (cy - (float(v["y"]) - height / 2)) / height
        self.editor.face_target = (min(1.0, max(0.0, tx)), min(1.0, max(0.0, ty)))
        self.editor.flags["replace_face"].set(True)
        self._layer_changed()

    # ── recording ────────────────────────────────────────────────────────────

    def mode(self) -> str:
        return MODES.code_of(self.mode_var.get(), "editable")

    def load_file(self, path: str) -> bool:
        """A dropped file: a video or picture for the layer whose box it was
        dropped on; elsewhere, for layer 2 (layer 1 when no camera is in use there)."""
        picture = os.path.splitext(path)[1].lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp")
        first, second = self.source_rows
        row = self._row_under_pointer()
        if row is None:
            row = second if first.code == "camera" and first.cameras else first
            if row is first and first.code != "camera" and first.paths:
                row = second
        kind = "picture" if picture else "video"
        row.kind.set(next(label for code, label in kinds() if code == kind))
        row.set_paths([path])
        return True

    def _row_under_pointer(self) -> SourceRow | None:
        """The layer box the mouse is over (where a file was just dropped)."""
        try:
            widget: tk.Misc | None = self.winfo_containing(*self.winfo_pointerxy())
        except (tk.TclError, KeyError):
            return None
        while widget is not None:
            row = next((r for r in self.source_rows if r is widget), None)
            if row is not None:
                return row
            widget = widget.master
        return None


def _find_devices() -> tuple[list[Any], list[tuple[str, str]]]:
    from core import recorder
    from core.webcam import devices

    mics = [m for m in recorder.audio_sources() if not m[0].endswith(".monitor")]
    return devices.cameras(), mics
