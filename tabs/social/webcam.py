"""
tabs/social/webcam.py - Webcam Studio: record yourself (and take photos)
from a camera, live, with two layers - each a camera, a video or a picture -
their looks, effects, face stickers, beauty, face replacing, background
cut-out and scene-matched lighting, a title and logo, a teleprompter, and a
voice changer.  Reaction mode plays a video full screen while you react.

Recordings are editable by default: the camera and microphone are kept as
they came, and the look can still be changed before the video is saved.
The work is core/webcam/; the settings panels are tabs/kit/webcam_*.py.
"""

from __future__ import annotations

import os
import time
import tkinter as tk
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING, Any

from core import paths, tasks, ui
from core.i18n import Labels, t, t_or
from core.queue_manager import TaskContext
from core.scaling import px
from core.webcam import names
from tabs import common
from tabs.base_tab import CLR, UI_FONT, BaseTab
from tabs.kit.reaction_window import ReactionWindow
from tabs.kit.tktyped import draw_image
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
from tabs.widgets import output_section, scroll_body

if TYPE_CHECKING:
    from core.webcam.compose import Layer, Scene
    from core.webcam.record import Take, TakeRecorder
    from core.webcam.studio import Studio

PREVIEW = (640, 360)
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
        self.take: Take | None = None
        self.recording: TakeRecorder | None = None
        self.instant_out = ""
        self._record_started = 0.0
        self._photo: tk.PhotoImage | None = None
        self._seen = -1
        self._picking = False
        self._reaction: ReactionWindow | None = None
        self._prompter_y = 0.0
        self._before_take: list[tuple[int, str, list[str]]] = []
        self._build_ui()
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
            command=self.toggle_record,
        )
        self.btn_record.pack(anchor="w", pady=px(2))
        tk.Button(
            bar,
            text=t_or("webcam.photo", "📷 Photo"),
            relief="flat",
            font=(UI_FONT, 11),
            command=self.photo,
        ).pack(anchor="w", pady=px(2))
        tk.Button(
            bar,
            text=t_or("webcam.react", "🎬 React full screen"),
            relief="flat",
            font=(UI_FONT, 11),
            command=self.react,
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
            command=self.save_take,
        )
        self.btn_save.pack(side="left")
        tk.Button(
            row,
            text=t_or("webcam.discard_take", "🗑 Discard and go live again"),
            relief="flat",
            command=self.discard_take,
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
        self.sound = SoundPanel(notebook, self.try_voice)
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
        self._poll()

    def _hidden(self) -> None:
        if self.recording is None and self._reaction is None and self.studio is not None:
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
            row.kind.set(next(label for code, label in _kinds() if code == v["kind"]))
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

    # ── the preview ──────────────────────────────────────────────────────────

    def _poll(self) -> None:
        studio = self.studio
        if studio is None or not studio.running or not self.winfo_exists():
            return
        data, n = studio.preview()
        if data and n != self._seen:
            self._seen = n
            try:
                self._photo = tk.PhotoImage(master=self, data=data, format="ppm")
            except tk.TclError:
                self._photo = None
            if self._photo is not None:
                self.screen.delete("all")
                draw_image(self.screen, px(PREVIEW[0]) // 2, px(PREVIEW[1]) // 2, self._photo)
                self._extras()
        self._status(studio)
        self.after(33, self._poll)

    def _status(self, studio: Studio) -> None:
        bits = [f"{studio.fps_seen:.0f} fps"]
        if self.recording is not None or studio.instant is not None:
            secs = time.monotonic() - self._record_started
            bits.insert(0, f"● {int(secs // 60)}:{int(secs % 60):02d}")
        problems = studio.errors()
        if problems:
            bits.append(problems[0][:70])
        self.state_lbl.config(text="   ".join(bits))

    def _extras(self) -> None:
        """The framing grid and the teleprompter: on the preview, never recorded."""
        w, h = px(PREVIEW[0]), px(PREVIEW[1])
        if self.overlays.grid_on.get():
            for k in (1, 2):
                self.screen.create_line(w * k / 3, 0, w * k / 3, h, fill="#FFFFFF", dash=(2, 4))
                self.screen.create_line(0, h * k / 3, w, h * k / 3, fill="#FFFFFF", dash=(2, 4))
        script = self.overlays.script()
        if self.overlays.prompter_on.get() and script:
            self._prompter_y -= float(self.overlays.prompter_speed.get()) * px(1)
            height = px(30) * (1 + script.count("\n") + len(script) // 45)
            if self._prompter_y < -height:
                self._prompter_y = float(h)
            self.screen.create_rectangle(
                0, 0, w, h * 0.4, fill="#000000", stipple="gray50", outline=""
            )
            self.screen.create_text(
                w / 2,
                self._prompter_y,
                text=script,
                fill="#FFFFFF",
                width=w - px(40),
                font=(UI_FONT, 15, "bold"),
                anchor="n",
            )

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

    @property
    def mode(self) -> str:
        return MODES.code_of(self.mode_var.get(), "editable")

    def toggle_record(self) -> None:
        if self.studio is None:
            return
        if self.recording is not None:
            self._stop_take()
        elif self.studio.instant is not None:
            self._stop_instant()
        elif self.mode == "instant":
            self._start_instant()
        else:
            self._start_take()

    def _folder(self) -> str:
        return paths.temp_dir("webcam_")

    def _start_take(self) -> None:
        assert self.studio is not None
        self.discard_take(quiet=True)
        self.recording = self.studio.record_take(self._folder(), self.sound.mic_id())
        self._record_started = time.monotonic()
        self.btn_record.config(text=t_or("webcam.stop", "■ Stop"))

    def _stop_take(self) -> None:
        recording, self.recording = self.recording, None
        self.btn_record.config(text=t_or("webcam.record", "● Record"))
        if recording is not None:
            tasks.submit(recording.finish, on_done=self._take_ready, name="WebcamTake")

    def _take_ready(self, take: Take) -> None:
        """An editable take: show it, replaying, with every setting still open
        (each camera layer now plays what it recorded)."""
        self.take = take
        self._before_take = [
            (i, row.kind.get(), list(row.paths)) for i, row in enumerate(self.source_rows)
        ]
        video = next(label for code, label in _kinds() if code == "video")
        for i, feed in enumerate(take.feeds):
            if feed and i < len(self.source_rows) and feed[0].path.startswith(take.folder):
                row = self.source_rows[i]
                row.kind.set(video)
                row.loop.set(True)
                row.set_paths([feed[0].path])
        minutes, seconds = divmod(int(take.length), 60)
        self.take_lbl.config(
            text=t_or(
                "webcam.take_ready",
                "{length} recorded.  Change anything you like - look, effects, stickers, layout, voice - "
                "then save it.  The preview replays it.",
            ).format(length=f"{minutes}:{seconds:02d}")
        )
        self.take_bar.pack(fill="x", pady=px(6))
        self.changed()

    def discard_take(self, quiet: bool = False) -> None:
        if self.take is None:
            return
        if not quiet and not messagebox.askyesno(
            t_or("webcam.take", "Your recording"),
            t_or("webcam.discard_ask", "Throw this recording away?"),
            parent=self,
        ):
            return
        self.take = None
        self.take_bar.pack_forget()
        for i, kind, files in self._before_take:
            row = self.source_rows[i]
            row.kind.set(kind)
            row.paths = files
            row.set_paths(files)
        self._before_take = []
        self.changed()

    def save_take(self) -> None:
        from core.vision.frames import Output
        from core.webcam import record

        take = self.take
        if take is None:
            return
        out = self.confirm_output(self.out_row.path or self._suggest(), [], default_ext=".mp4")
        if not out:
            return
        self.out_row.set(out)
        scene = self.scene()
        sound = record.Sound(
            self.sound.mic_id() and "mic",
            self.sound.voice_filter(),
            float(self.sound.mic_volume.get()),
            float(self.sound.video_volume.get()),
        )
        how = Output.using(self.encoder.video_encode(common.container_of(out)))

        def work(ctx: TaskContext) -> None:
            ctx.log(t_or("webcam.rendering", "Making the video with your chosen look…"))
            record.render_take(
                take,
                scene,
                sound,
                ctx.output(out),
                how,
                progress=ctx.progress,
                cancelled=ctx.cancelled,
            )

        self.run_worker(
            work,
            self.console,
            on_done=lambda rc: self.show_result(rc, out),
            btn=self.btn_save,
            output=out,
            name="Webcam Studio",
        )

    def _start_instant(self) -> None:
        from core.vision.frames import Output

        assert self.studio is not None
        out = self.confirm_output(self.out_row.path or self._suggest(), [], default_ext=".mp4")
        if not out:
            return
        self.out_row.set(out)
        self.instant_out = out
        how = Output.using(self.encoder.video_encode("mkv"))
        self.studio.record_instant(self._folder(), self.sound.mic_id(), how)
        self._record_started = time.monotonic()
        self.btn_record.config(text=t_or("webcam.stop", "■ Stop"))

    def _stop_instant(self) -> None:
        from core.webcam import record

        assert self.studio is not None
        self.btn_record.config(text=t_or("webcam.record", "● Record"))
        started = self._record_started
        result = self.studio.stop_instant()
        if result is None:
            return
        video, mic, length = result
        videos = self.studio.video_segments(started, started + length)
        sound = record.Sound(
            self.sound.mic_id(),
            self.sound.voice_filter(),
            float(self.sound.mic_volume.get()),
            float(self.sound.video_volume.get()),
        )
        out = self.instant_out
        cmd = record.finish_instant(video, mic, sound, videos, length, out)
        self.run_ffmpeg(
            cmd,
            self.console,
            on_done=lambda rc: self.show_result(rc, out),
            output=out,
            name="Webcam Studio",
        )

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
        row.kind.set(next(label for code, label in _kinds() if code == kind))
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

    # ── reaction mode ────────────────────────────────────────────────────────

    def react(self) -> None:
        if self.studio is None:
            return
        video = next(
            (i for i, row in enumerate(self.source_rows) if row.code == "video" and row.paths), None
        )
        if video is None:
            messagebox.showinfo(
                t_or("webcam.react", "🎬 React full screen"),
                t_or(
                    "webcam.react_how",
                    "Choose the video to react to for one layer (Sources), and a camera for the other.",
                ),
                parent=self,
            )
            return
        self.restarts[video] += 1  # start it from the beginning
        self.changed()
        self.after(300, lambda: self._react_go(video))

    def _react_go(self, video: int) -> None:
        from core.webcam.studio import ppm

        studio = self.studio
        assert studio is not None
        self.discard_take(quiet=True)
        self.recording = studio.record_take(self._folder(), self.sound.mic_id())
        self._record_started = time.monotonic()
        if not self.source_rows[video].loop.get():
            studio.on_video_end = lambda: ui.call_soon(self._react_end)

        def frame(size: tuple[int, int]) -> bytes:
            src = studio.source(video)
            return ppm(src.latest()[0] if src is not None else None, size)

        def me(size: tuple[int, int]) -> bytes:
            return ppm(studio.preview_image(), size)

        self._reaction = ReactionWindow(self, frame, self._react_closed, me)

    def _react_end(self) -> None:
        if self._reaction is not None:
            self._reaction.close()

    def _react_closed(self) -> None:
        self._reaction = None
        if self.studio is not None:
            self.studio.on_video_end = None
        self._stop_take()

    # ── photos and the voice test ────────────────────────────────────────────

    def photo(self) -> None:
        delay = int(self.photos.timer.get() or 0)
        if delay:
            self._countdown(delay)
        else:
            self._shoot(int(self.photos.burst.get()), [])

    def _countdown(self, left: int) -> None:
        if left <= 0:
            self._shoot(int(self.photos.burst.get()), [])
            return
        self.state_lbl.config(text=f"📷 {left}…")
        self.after(1000, lambda: self._countdown(left - 1))

    def _shoot(self, left: int, shots: list[Any]) -> None:
        from core.webcam import record

        image = self.studio.photo() if self.studio is not None else None
        if image is None:
            return
        shots.append(image)
        if self.photos.flash.get():
            self.screen.create_rectangle(
                0, 0, px(PREVIEW[0]), px(PREVIEW[1]), fill="#FFFFFF", outline=""
            )
        folder = os.path.dirname(self.out_row.path or self._suggest())
        stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
        path = os.path.join(folder, f"photo_{stamp}_{len(shots)}{self.photos.ext()}")
        if record.save_photo(image, path, int(self.photos.quality.get())):
            self.log(self.console, t_or("webcam.photo_saved", "Saved {path}").format(path=path))
        if left > 1:
            self.after(700, lambda: self._shoot(left - 1, shots))
        elif self.photos.strip.get() and len(shots) > 1:
            strip = os.path.join(folder, f"photo_strip_{stamp}{self.photos.ext()}")
            if record.save_photo(record.photo_strip(shots), strip, int(self.photos.quality.get())):
                self.log(
                    self.console, t_or("webcam.photo_saved", "Saved {path}").format(path=strip)
                )

    def try_voice(self) -> None:
        from core.webcam import record

        mic = self.sound.mic_id()
        if not mic:
            return
        wav = os.path.join(paths.temp_dir("voice_"), "try.wav")
        grab, play = record.voice_test(mic, wav, self.sound.voice_filter())
        self.log(self.console, t_or("webcam.voice_listening", "Speak now - recording 5 seconds…"))

        def run() -> None:
            from core import proc

            proc.run(grab, timeout=20)
            proc.run(play, timeout=30)

        tasks.submit(run, name="VoiceTest")


def _find_devices() -> tuple[list[Any], list[tuple[str, str]]]:
    from core import recorder
    from core.webcam import devices

    mics = [m for m in recorder.audio_sources() if not m[0].endswith(".monitor")]
    return devices.cameras(), mics


def _kinds() -> list[tuple[str, str]]:
    from tabs.kit.webcam_panels import KINDS

    return list(KINDS.items())
