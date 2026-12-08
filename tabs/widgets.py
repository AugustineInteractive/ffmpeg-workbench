"""
tabs/widgets.py - Reusable composite widgets for tool tabs.

FramePreview
    Shows the frame of a video at any time position inside the app (no
    external player window).  Frames are decoded by FFmpeg in a background
    thread; while the user drags a slider only the newest request is kept, so
    scrubbing stays responsive on long files.

CompareView
    Before/after FramePreviews of one video with a shared time slider; the
    "after" side shows a live FFmpeg filter (colour grades, LUTs, keys...).

FileRow
    Label + entry + Browse button bound to a StringVar - the entry is the
    single source of truth, so typed or pasted paths work too.

EncoderPanel
    Codec / quality / speed / hardware-acceleration controls backed by
    core/encoders.py.  ``panel.video_encode(container)`` returns a
    :class:`core.encoders.VideoEncode` with correct arguments for whichever
    encoder (software or GPU) is selected and actually works on this machine.
"""

from __future__ import annotations

import base64
import contextlib
import logging
import os
import threading
import tkinter as tk
from collections.abc import Callable, Sequence
from tkinter import ttk
from typing import Any, TypeVar

from core import encoders, tasks
from core import ffmpeg as ff
from core import proc as _proc
from core.errors import AppError
from core.i18n import Labels, t, t_or
from core.scaling import px
from core.skins import MONO_FONT, UI_FONT
from tabs import framestep
from tabs.kit.tktyped import combo_values, draw_image, linked_scrollbar

logger = logging.getLogger("crossfader.widgets")


def _clr() -> dict[str, str]:
    from tabs.base_tab import CLR

    return CLR


# ─────────────────────────────────────────────────────────────────────────────
#  FramePreview
# ─────────────────────────────────────────────────────────────────────────────


class FramePreview(tk.Frame):
    """In-app still-frame viewer for a video file."""

    def __init__(
        self,
        parent: tk.Misc,
        width: int = 480,
        height: int = 270,
        show_time: bool = True,
        on_click: Callable[[], None] | None = None,
    ) -> None:
        clr = _clr()
        super().__init__(parent, bg=clr["bg"])
        self._pw, self._ph = px(width), px(height)  # design px -> screen px
        self._path: str | None = None
        self._duration = 0.0
        self._photo: tk.PhotoImage | None = None
        self._lock = threading.Lock()
        self._wanted: float | None = None  # newest requested time
        self._busy = False
        self._shown_t: float | None = None
        self._last_at = 0.0
        self._vf = ""  # optional preview filter
        self._keep_time = False
        self._gen = 0  # bumps on every load()
        self._play_gen = 0  # bumps when live playback starts or stops
        self._player: Any = None  # the FFmpeg process feeding live playback
        self.on_play_end: Callable[[], None] | None = None
        self.after_draw: Callable[[], None] | None = None  # called after each new frame
        #: makes the shown frame instead of FFmpeg: (path, seconds, width, height) -> PNG
        #: bytes (a tool that changes frames in Python, such as Background Remover)
        self.make_frame: Callable[[str, float, int, int], bytes | None] | None = None
        self.canvas = tk.Canvas(
            self,
            width=self._pw,
            height=self._ph,
            bg="#000000",
            highlightthickness=px(1),
            highlightbackground=clr["border"],
            cursor="hand2" if on_click else "",
        )
        self.canvas.pack()
        self._time_lbl: tk.Label | None = None
        if show_time:
            self._time_lbl = tk.Label(
                self, text="", bg=clr["bg"], fg=clr["fgdim"], font=(MONO_FONT, 8)
            )
            self._time_lbl.pack(anchor="e")
        if on_click:
            self.canvas.bind("<Button-1>", lambda _e: on_click())
        self._placeholder(t_or("preview.no_file", "No video loaded"))
        # hidden (another page shown) or closed: live playback stops
        self.bind("<Unmap>", lambda e: self.stop() if e.widget is self else None)
        self.bind("<Destroy>", lambda e: self.stop() if e.widget is self else None)

    # ── public ───────────────────────────────────────────────────────────────

    def load(self, path: str | None, duration: float | None = None, at: float = 0.0) -> None:
        """Set the source file and show the frame at *at* seconds."""
        self.stop()
        self._gen += 1
        self._path = path or None
        self._shown_t = None
        if not self._path:
            self._duration = 0.0
            self._placeholder(t_or("preview.no_file", "No video loaded"))
            return
        if duration is None:
            info = ff.try_probe(self._path)
            duration = info.duration if info else 0.0
            if info is not None and not info.has_video:
                self._placeholder(t_or("preview.audio_only", "Audio file — no picture"))
                return
        self._duration = max(0.0, float(duration or 0.0))
        self._placeholder(t_or("preview.loading", "Loading preview…"))
        self.show(at)

    def show(self, at: float) -> None:
        """Request the frame at *at* seconds (coalesced, non-blocking)."""
        if not self._path:
            return
        if self._duration:
            at = max(0.0, min(float(at), max(0.0, self._duration - 0.04)))
        self._last_at = at
        with self._lock:
            self._wanted = at
            if self._busy:
                return
            self._busy = True
        tasks.submit(self._worker, name="FramePreview", pool="preview")

    def clear(self) -> None:
        self.load(None)

    def refresh(self) -> None:
        """Make the shown frame again (its settings changed)."""
        self._gen += 1
        self.show(self._last_at)

    # ── live playback ────────────────────────────────────────────────────────

    @property
    def playing(self) -> bool:
        return self._player is not None

    def play(self, seconds: float = 5.0, fps: int = 20, *, loop: bool = True) -> None:
        """Play *seconds* from the shown moment, live, through the preview
        filter - over and over while *loop*, until :meth:`stop`."""
        self.stop()
        if not self._path:
            return
        info = ff.try_probe(self._path)
        if info is None or not info.has_video:
            return
        size = ff.fit_even(*info.require_video().display_size, self._pw, self._ph)
        at = self._last_at
        if self._duration:
            at = min(at, max(0.0, self._duration - 0.5))
        self._play_gen += 1
        gen, path, vf = self._play_gen, self._path, self._vf
        self._player = True  # playing from now on; the process follows
        # its own thread: a stream runs for as long as it plays, and must not
        # hold up the still-frame previews' small pool
        tasks.start_service(
            lambda: self._stream(gen, path, at, size, (seconds, fps, loop), vf),
            name="LivePreview",
        )

    def stop(self) -> None:
        """Stop live playback (the last frame stays on show)."""
        self._play_gen += 1
        player, self._player = self._player, None
        if player is not None and player is not True:
            tasks.submit(lambda: _proc.kill_tree(player, grace=0.5), name="LivePreviewStop")

    def _stream(
        self,
        gen: int,
        path: str,
        at: float,
        size: tuple[int, int],
        timing: tuple[float, int, bool],
        vf: str,
    ) -> None:
        from core import ui

        seconds, fps, loop = timing
        w, h = size
        frame_bytes = w * h * 3
        header = f"P6 {w} {h} 255 ".encode("ascii")
        while gen == self._play_gen:
            cmd = ff.live_frames_cmd(path, at, size, seconds=seconds, fps=fps, vf=vf)
            proc = _proc.spawn(cmd, stdout=_proc.PIPE, stderr=_proc.DEVNULL)
            if gen != self._play_gen:
                _proc.kill_tree(proc, grace=0.5)
                return
            self._player = proc
            stdout = proc.stdout
            shown = 0
            while gen == self._play_gen and stdout is not None:
                buf = stdout.read(frame_bytes)
                if len(buf) < frame_bytes:
                    break
                shown += 1
                ui.call_soon(self._apply_raw, gen, header + buf, at)
            _proc.kill_tree(proc, grace=0.5)
            if not loop or shown == 0:
                break
        if gen == self._play_gen:
            ui.call_soon(self._play_ended, gen)

    def _apply_raw(self, gen: int, ppm: bytes, at: float) -> None:
        if gen != self._play_gen or not self.winfo_exists():
            return
        try:
            photo = tk.PhotoImage(master=self, data=ppm, format="ppm")  # raw: no base64 step
        except tk.TclError:
            return
        self._photo = photo
        self.canvas.delete("all")
        draw_image(self.canvas, self._pw // 2, self._ph // 2, photo)
        self._shown_t = at
        if self.after_draw is not None:
            self.after_draw()

    def _play_ended(self, gen: int) -> None:
        if gen != self._play_gen:
            return
        self._player = None
        if self.on_play_end is not None:
            self.on_play_end()

    def set_filter(self, vf: str, keep_time: bool = False) -> None:
        """Show frames through FFmpeg filter chain *vf* ("" = untouched).
        *keep_time* is needed for time-based filters such as subtitles.
        Live playback restarts with the new filter."""
        if (vf or "") == self._vf and keep_time == self._keep_time:
            return
        self._vf = vf or ""
        self._keep_time = keep_time
        if self.playing:
            self.play()
        elif self._path:
            self.show(self._last_at)

    @property
    def position(self) -> float:
        return self._last_at

    @property
    def path(self) -> str | None:
        return self._path

    # ── internals ────────────────────────────────────────────────────────────

    def _placeholder(self, text: str) -> None:
        self.canvas.delete("all")
        self._photo = None
        self.canvas.create_text(
            self._pw // 2, self._ph // 2, text=text, fill="#777777", font=(UI_FONT, 10)
        )
        if self._time_lbl is not None:
            self._time_lbl.config(text="")

    def _worker(self) -> None:
        # Serves the newest request until none is left.  The request is read
        # together with the current file/filter generation: a reload while a
        # frame is being grabbed must be served too, never dropped (the view
        # would otherwise stay on "Loading preview..." for good).
        while True:
            with self._lock:
                at = self._wanted
                self._wanted = None
                if at is None:
                    self._busy = False
                    return
                gen, path, vf, keep = self._gen, self._path, self._vf, self._keep_time
            if self.make_frame is not None:
                try:
                    png = self.make_frame(path or "", at, self._pw, self._ph)
                except Exception:  # a preview must never take the page down
                    logger.warning("make_frame failed", exc_info=True)
                    png = None
            else:
                png = ff.grab_frame_png(
                    path or "", at, width=self._pw, height=self._ph, vf=vf, keep_time=keep
                )
            self._deliver(gen, at, png)

    def _deliver(self, gen: int, at: float, png: bytes | None) -> None:
        from core import ui

        ui.call_soon(self._apply, gen, at, png)

    def _apply(self, gen: int, at: float, png: bytes | None) -> None:
        try:
            if gen != self._gen or not self.winfo_exists():
                return
        except tk.TclError:  # the window closed while the frame was being made
            return
        if png is None:
            self._placeholder(t_or("preview.failed", "Could not decode a frame here"))
            return
        try:
            photo = tk.PhotoImage(master=self, data=base64.b64encode(png).decode("ascii"))
        except tk.TclError:
            self._placeholder(t_or("preview.failed", "Could not decode a frame here"))
            return
        self._photo = photo
        self.canvas.delete("all")
        draw_image(self.canvas, self._pw // 2, self._ph // 2, photo)
        self._shown_t = at
        if self._time_lbl is not None:
            self._time_lbl.config(text=ff.format_time(at))
        if self.after_draw is not None:
            self.after_draw()

    def image_box(self) -> tuple[int, int, int, int] | None:
        """(x0, y0, width, height) of the frame on the canvas, None before one is shown."""
        if self._photo is None:
            return None
        w, h = self._photo.width(), self._photo.height()
        return (self._pw - w) // 2, (self._ph - h) // 2, w, h


# ─────────────────────────────────────────────────────────────────────────────
#  CompareView
# ─────────────────────────────────────────────────────────────────────────────


class CompareView(tk.Frame):
    """Before / after preview of one video with a shared position slider."""

    def __init__(
        self,
        parent: tk.Misc,
        width: int = 360,
        height: int = 203,
        before_label: str = "",
        after_label: str = "",
    ) -> None:
        clr = _clr()
        super().__init__(parent, bg=clr["bg"])
        row = tk.Frame(self, bg=clr["bg"])
        row.pack()
        self.views: list[FramePreview] = []
        for label in (
            before_label or t_or("preview.before", "Before"),
            after_label or t_or("preview.after", "After"),
        ):
            col = tk.Frame(row, bg=clr["bg"])
            col.pack(side="left", padx=px(4))
            tk.Label(
                col, text=label, bg=clr["bg"], fg=clr["fgdim"], font=(UI_FONT, 9, "bold")
            ).pack(anchor="w")
            view = FramePreview(col, width, height, show_time=False)
            view.pack()
            self.views.append(view)
        self.view_before, self.view_after = self.views[0], self.views[1]
        bar = tk.Frame(self, bg=clr["bg"])
        bar.pack(fill="x", pady=px(4, 0))
        self._play_text = (
            t_or("preview.play_live", "▶ Play"),
            t_or("preview.stop_live", "⏹ Stop"),
        )
        self.play_btn = tk.Button(
            bar,
            text=self._play_text[0],
            relief="flat",
            cursor="hand2",
            command=self.toggle_play,
        )
        self.play_btn.pack(side="left", padx=px(4, 0))
        self._pos = tk.DoubleVar(value=0.0)
        self._scale = ttk.Scale(
            bar, from_=0.0, to=1.0, variable=self._pos, command=lambda _v: self._moved()
        )
        self._scale.pack(side="left", fill="x", expand=True, padx=px(4, 8))
        framestep.slider(self._scale, self.view_before)  # , and . step a frame
        self._time = tk.Label(
            bar, text="", width=12, bg=clr["bg"], fg=clr["fgdim"], font=(MONO_FONT, 9)
        )
        self._time.pack(side="right")
        self._duration = 0.0
        self.views[1].on_play_end = self._play_ended

    # live playback: a few seconds from the slider, both sides at once, looping
    @property
    def playing(self) -> bool:
        return self.view_after.playing

    def toggle_play(self) -> None:
        if self.playing:
            self.stop()
        else:
            self.play()

    def play(self) -> None:
        for view in self.views:
            view.play()
        if self.view_after.playing:
            self.play_btn.config(text=self._play_text[1])

    def stop(self) -> None:
        for view in self.views:
            view.stop()
        self.play_btn.config(text=self._play_text[0])
        if self.view_after.path:
            for view in self.views:
                view.show(self.position)

    def _play_ended(self) -> None:
        self.play_btn.config(text=self._play_text[0])

    def load(self, path: str | None, at: float | None = None) -> None:
        self.stop()
        info = ff.try_probe(path) if path else None
        self._duration = info.duration if info else 0.0
        pos = at if at is not None else self._duration * 0.25
        self._scale.configure(to=max(self._duration, 0.01))
        self._pos.set(pos)
        for view in self.views:
            view.load(path, self._duration, pos)
        self._time.config(text=ff.format_time(pos) if path else "")

    def set_filter(self, vf: str, keep_time: bool = False) -> None:
        self.view_after.set_filter(vf, keep_time)

    @property
    def position(self) -> float:
        return float(self._pos.get())

    def _moved(self) -> None:
        pos = self.position
        self._time.config(text=ff.format_time(pos))
        for view in self.views:
            view.show(pos)
        if self.playing:  # play on from the new place
            self.play()


# ─────────────────────────────────────────────────────────────────────────────
#  FileRow
# ─────────────────────────────────────────────────────────────────────────────


class FileRow(tk.Frame):
    """``Label [entry......] [Browse]`` bound to a StringVar, for choosing a file.

    The entry is the single source of truth: :attr:`path` reads it at the
    moment it is needed, so typed and pasted paths work exactly like
    browsed ones.  *on_change(path)* fires (debounced) when the entry holds
    an existing file."""

    def __init__(
        self,
        parent: tk.Misc,
        label: str,
        var: tk.StringVar | None = None,
        *,
        kind: str = "video",
        width: int = 56,
        label_width: int = 16,
        on_change: Callable[[str], object] | None = None,
        drops: str = "",
    ) -> None:
        clr = _clr()
        super().__init__(parent, bg=clr["bg"])
        self.var = var if var is not None else tk.StringVar()
        self._kind = kind
        self._drops = drops  # the kind of dropped file this box takes, when not *kind*
        self._on_change = on_change
        self._job: str | None = None
        tk.Label(
            self,
            text=label,
            width=label_width,
            anchor="w",
            bg=clr["bg"],
            fg=clr["fg"],
            font=(UI_FONT, 10, "bold"),
        ).pack(side="left")
        # the buttons are packed from the right first, the box last: in a narrow
        # row the box gives way, never a button's name
        self._browse_btn = tk.Button(
            self, text=self._button_text(), command=self._browse, cursor="hand2", relief="flat"
        )
        self._browse_btn.pack(side="right")
        self.entry = tk.Entry(self, textvariable=self.var, width=width, relief="flat")
        self.entry.pack(side="left", fill="x", expand=True, padx=px(6))
        if on_change is not None:
            self.var.trace_add("write", self._changed)

    @property
    def path(self) -> str:
        return self.var.get().strip().strip('"').strip()

    @property
    def kind(self) -> str:
        """The kind of file this box takes (tabs/kit/dialogs kinds)."""
        return self._kind

    @property
    def drop_kind(self) -> str:
        """The kind of dropped file that goes in this box (tabs/kit/drop_route.py)."""
        return self._drops or self._kind

    def set(self, path: str) -> None:
        self.var.set(path)

    def _button_text(self) -> str:
        return t_or("btn.browse", "Browse…")

    def _choose(self) -> str:
        from tabs.kit import dialogs

        return dialogs.ask_open(self._kind, parent=self)

    def _accepts(self, path: str) -> bool:
        return os.path.isfile(path)

    def _browse(self) -> None:
        chosen = self._choose()
        if chosen:
            self.var.set(chosen)
            self._fire()  # a chosen file needs no typing pause

    def _changed(self, *_a: object) -> None:
        if self._job is not None:
            with contextlib.suppress(tk.TclError):
                self.after_cancel(self._job)
        self._job = self.after(350, self._fire)

    def flush(self) -> None:
        """Tell *on_change* now, if it is still waiting for typing to pause."""
        if self._job is not None:
            self._fire()

    def _fire(self) -> None:
        if self._job is not None:
            with contextlib.suppress(tk.TclError):
                self.after_cancel(self._job)
        self._job = None
        path = self.path
        if self._on_change is not None and path and self._accepts(path):
            self._on_change(path)


def show_in_folder(path: str) -> bool:
    """Open the file manager at *path*: its folder with the file selected when
    it has been saved, else the nearest folder of it that exists."""
    from core.hardware import open_in_explorer, reveal_file
    from core.outputs import saved_file

    path = path.strip().strip('"').strip()
    if not path:
        return False
    saved = saved_file(path) if not os.path.isdir(path) else ""
    if saved:
        return reveal_file(saved)
    folder = path if os.path.isdir(path) else os.path.dirname(path)
    while folder and not os.path.isdir(folder) and os.path.dirname(folder) != folder:
        folder = os.path.dirname(folder)
    return bool(folder) and os.path.isdir(folder) and open_in_explorer(folder)


def open_folder_button(parent: tk.Misc, path: Callable[[], str]) -> tk.Button:
    """ "📁 Open folder": shows where *path()* is saved (the file selected)."""
    return tk.Button(
        parent,
        text=t_or("common.open_folder", "📁 Open folder"),
        command=lambda: show_in_folder(path()),
        cursor="hand2",
        relief="flat",
    )


class SaveRow(FileRow):
    """``Label [entry......] [Save as…] [📁 Open folder]``: where an output
    goes.  *suggest()* proposes a name when the row is empty; the dialog adds
    *ext* (or what *ext()* says now, for a page whose output type is a choice)
    when the name has none.  Open folder shows the saved file in its folder."""

    def __init__(
        self,
        parent: tk.Misc,
        label: str,
        var: tk.StringVar | None = None,
        *,
        kind: str = "video",
        ext: str | Callable[[], str] = ".mp4",
        suggest: Callable[[], str] | None = None,
    ) -> None:
        self._ext, self._suggest = ext, suggest
        super().__init__(parent, label, var, kind=kind)
        self.open_btn = open_folder_button(self, lambda: self.path)
        self.open_btn.pack(side="right", padx=px(6, 0), before=self._browse_btn)

    @property
    def ext(self) -> str:
        """The extension a name gets when it has none."""
        return self._ext() if callable(self._ext) else self._ext

    def _button_text(self) -> str:
        return t_or("common.save_as", "Save as…")

    def _choose(self) -> str:
        from tabs.kit import dialogs

        current = self.path or (self._suggest() if self._suggest else "")
        ext = self._ext() if callable(self._ext) else self._ext
        return dialogs.ask_save(current, kind=self._kind, defaultextension=ext, parent=self)

    def _accepts(self, path: str) -> bool:
        return True


class FolderRow(FileRow):
    """``Label [entry......] [Choose…]``: a folder (where outputs go; with
    *open_button*, a "📁 Open folder" button opens it - or, left empty, the
    folder of *fallback()*: say the page's last result)."""

    def __init__(
        self,
        parent: tk.Misc,
        label: str,
        var: tk.StringVar | None = None,
        *,
        width: int = 56,
        label_width: int = 16,
        open_button: bool = False,
        fallback: Callable[[], str] | None = None,
    ) -> None:
        super().__init__(parent, label, var, kind="folder", width=width, label_width=label_width)
        if open_button:  # an empty row ("next to the source"): where *fallback()* says
            where = (lambda: self.path or fallback()) if fallback else (lambda: self.path)
            open_folder_button(self, where).pack(
                side="right", padx=px(6, 0), before=self._browse_btn
            )

    def _button_text(self) -> str:
        return t_or("btn.choose_folder", "Choose…")

    def _choose(self) -> str:
        from tabs.kit import dialogs

        return dialogs.ask_directory(parent=self, initialdir=self.path or None)

    def _accepts(self, path: str) -> bool:
        return os.path.isdir(path)


# ─────────────────────────────────────────────────────────────────────────────
#  scroll_body
# ─────────────────────────────────────────────────────────────────────────────


def scroll_body(
    parent: tk.Misc, *, height: int | None = None, on_resize: Callable[[int], object] | None = None
) -> tk.Frame:
    """Fill *parent* with a vertically scrolling area and return the inner
    frame to build into.  The mouse wheel works over any child (the app's
    global wheel handler scrolls the nearest canvas with a scroll command).

    *height* makes it a list of that height (filling the width only);
    *on_resize(width)* is told when the visible width changes (to reflow)."""
    clr = _clr()
    outer = tk.Frame(parent, bg=clr["bg"])
    outer.pack(fill="x" if height else "both", expand=not height)
    canvas = tk.Canvas(outer, bg=clr["bg"], highlightthickness=0, yscrollincrement=px(20))
    if height:
        canvas.configure(height=px(height))
    vsb = linked_scrollbar(outer, canvas)
    inner = tk.Frame(canvas, bg=clr["bg"])
    win = canvas.create_window((0, 0), window=inner, anchor="nw")
    inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))

    def resized(e: tk.Event) -> None:
        canvas.itemconfigure(win, width=e.width)
        if on_resize is not None:
            on_resize(e.width)

    canvas.bind("<Configure>", resized)
    vsb.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)
    return inner


# ─────────────────────────────────────────────────────────────────────────────
#  EncoderPanel
# ─────────────────────────────────────────────────────────────────────────────

_CODEC_LABELS = Labels(
    "encoder.codec",
    {
        "h264": "H.264 / AVC (most compatible)",
        "hevc": "H.265 / HEVC (smaller files)",
        "av1": "AV1 (smallest, slower)",
        "vp9": "VP9 (WebM)",
        "prores": "ProRes 422 (editing)",
        "dnxhr": "DNxHR (editing)",
        "ffv1": "FFV1 (lossless archive)",
    },
)
_QUALITY_LABELS = Labels(
    "encoder.quality_level",
    {"very_high": "Very High", "high": "High", "good": "Good", "low": "Low", "lowest": "Lowest"},
)
_SPEED_LABELS = Labels(
    "encoder.speed_level",
    {
        "fastest": "Fastest",
        "fast": "Fast",
        "balanced": "Balanced",
        "slow": "Slow (smaller)",
        "slowest": "Slowest (smallest)",
    },
)


class EncoderPanel(tk.Frame):
    """Video encoder choice: codec, quality, speed, GPU, 10-bit."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        codecs: tuple[str, ...] = ("h264", "hevc", "av1", "vp9"),
        default_codec: str = "h264",
        default_quality: str = "high",
        default_speed: str = "balanced",
        show_ten_bit: bool = True,
        on_change: Callable[[], None] | None = None,
    ) -> None:
        clr = _clr()
        super().__init__(parent, bg=clr["bg"])
        self._on_change = on_change
        self._codecs = [(c, label) for c, label in _CODEC_LABELS.items() if c in codecs]
        self._codec_var = tk.StringVar(
            value=dict(self._codecs).get(default_codec, self._codecs[0][1])
        )
        self._quality_var = tk.StringVar(
            value=_QUALITY_LABELS[encoders.quality_key(default_quality)]
        )
        self._speed_var = tk.StringVar(
            value=_SPEED_LABELS.get(default_speed) or _SPEED_LABELS["balanced"]
        )
        self._hw_var = tk.StringVar(value=t_or("encoder.hw_auto", "Auto (use GPU if available)"))
        self._ten_bit = tk.BooleanVar(value=False)

        codec = [v for _, v in self._codecs]
        self._choice(0, 0, t_or("encoder.codec", "Codec"), self._codec_var, codec, 30)
        quality = list(_QUALITY_LABELS.values())
        self._choice(0, 2, t_or("encoder.quality", "Quality"), self._quality_var, quality, 11)
        speed = list(_SPEED_LABELS.values())
        self._choice(1, 0, t_or("encoder.speed", "Speed"), self._speed_var, speed, 30)
        self._hw_box = self._choice(1, 2, t_or("encoder.hardware", "Encoder"), self._hw_var, [], 26)
        if show_ten_bit:
            tk.Checkbutton(
                self,
                text=t_or("encoder.ten_bit", "10-bit colour (HDR-safe, less compatible)"),
                variable=self._ten_bit,
                bg=clr["bg"],
                fg=clr["fg"],
                selectcolor=clr["input_bg"],
                activebackground=clr["bg"],
                command=self._changed,
            ).grid(row=2, column=1, columnspan=3, sticky="w")
        self._status = tk.Label(self, text="", bg=clr["bg"], fg=clr["fgdim"], font=(UI_FONT, 8))
        self._status.grid(row=3, column=0, columnspan=4, sticky="w", pady=px(2, 0))
        self._hw_choices = [
            ("auto", self._hw_var.get()),
            ("off", t_or("encoder.hw_off", "Software (best quality per MB)")),
        ]
        self._hw_box.config(values=[v for _, v in self._hw_choices])
        tasks.submit(encoders.working_hw_kinds, on_done=self._hw_detected, name="EncoderPanelProbe")
        self._changed(notify=False)  # the owner is still being built: don't call back into it yet

    def _choice(
        self, row: int, col: int, label: str, var: tk.StringVar, values: list[str], width: int
    ) -> ttk.Combobox:
        """A label and its drop-down at (*row*, *col*); a change updates the encoder."""
        clr = _clr()
        first = col == 0
        tk.Label(self, text=label, bg=clr["bg"], fg=clr["fg"], font=(UI_FONT, 9)).grid(
            row=row,
            column=col,
            sticky="w",
            padx=px(0, 6) if first else px(14, 6),
            pady=px(2) if first else 0,
        )
        box = ttk.Combobox(self, textvariable=var, state="readonly", width=width, values=values)
        box.grid(row=row, column=col + 1, sticky="w", pady=px(2) if first else 0)
        box.bind("<<ComboboxSelected>>", lambda _e: self._changed())
        return box

    def _hw_detected(self, kinds: list[str]) -> None:
        if not self.winfo_exists():
            return
        for k in kinds:
            self._hw_choices.append((k, encoders.HW_LABELS.get(k) or k))
        self._hw_box.config(values=[v for _, v in self._hw_choices])
        self._changed()

    def _key(self, var: tk.StringVar, pairs: list[tuple[str, str]], default: str) -> str:
        rev = {v: k for k, v in pairs}
        return rev.get(var.get(), default)

    # ── public API ──────────────────────────────────────────────────────────

    @property
    def codec(self) -> str:
        return self._key(self._codec_var, self._codecs, self._codecs[0][0])

    @property
    def quality(self) -> str:
        return self._key(self._quality_var, list(_QUALITY_LABELS.items()), "high")

    @property
    def speed(self) -> str:
        return self._key(self._speed_var, list(_SPEED_LABELS.items()), "balanced")

    @property
    def hw(self) -> str:
        return self._key(self._hw_var, self._hw_choices, "auto")

    @property
    def ten_bit(self) -> bool:
        return bool(self._ten_bit.get())

    def set_codec(self, codec: str) -> None:
        label = dict(self._codecs).get(codec)
        if label:
            self._codec_var.set(label)
            self._changed()

    def video_encode(
        self, container: str = "mp4", rate: encoders.Rate | None = None
    ) -> encoders.VideoEncode:
        hw = self.hw
        if self.codec in ("prores", "dnxhr", "ffv1"):
            hw = "off"
        return encoders.video(
            self.codec,
            self.quality,
            speed=self.speed,
            hw=hw,
            ten_bit=self.ten_bit,
            container=container,
            rate=rate,
        )

    def _changed(self, notify: bool = True) -> None:
        if self.hw == "auto" and not encoders.hw_known():
            # the GPU test runs in the background (_hw_detected calls back): don't run it here
            if notify and self._on_change:
                self._on_change()
            return
        try:
            ve = self.video_encode()
            self._status.config(text=t_or("encoder.using", "Will encode with") + f": {ve.label}")
        except (ValueError, KeyError, AppError, tk.TclError):  # AppError: the GPU probe
            logger.debug("_changed: best-effort step failed", exc_info=True)
        if notify and self._on_change:
            self._on_change()


# ─────────────────────────────────────────────────────────────────────────────
#  FramePicker - choose a time by looking at the frames (for tools without a preview)
# ─────────────────────────────────────────────────────────────────────────────


class FramePicker(tk.Toplevel):
    """A small window to find a moment: the frame, a slider, ◀ ▶ buttons and
    the , and . keys (Shift: a second).  "Use this frame" puts its time into
    *var*."""

    def __init__(
        self,
        parent: tk.Misc,
        path: str,
        var: tk.StringVar,
        fmt: Callable[[float], str] = ff.format_time,
        title: str = "Pick a frame",
    ) -> None:
        super().__init__(parent)
        clr = _clr()
        self.configure(bg=clr["bg"])
        self.title(title)
        self.transient(parent.winfo_toplevel())
        self._var, self._fmt = var, fmt
        info = ff.try_probe(path)
        self._fps = framestep.fps_of(path)
        dur = info.duration if info else 0.0
        self.preview = FramePreview(self, 480, 270, show_time=False)
        self.preview.pack(padx=px(12), pady=px(12, 4))
        self.pos = tk.DoubleVar(value=0.0)
        self.slider = ttk.Scale(
            self,
            from_=0.0,
            to=max(0.0, dur - 1.0 / self._fps),
            variable=self.pos,
            command=lambda _v: self._moved(),
        )
        self.slider.pack(fill="x", padx=px(12))
        framestep.slider(self.slider, lambda: self._fps)
        self._build_controls()
        self.bind("<Return>", lambda _e: self._use())
        self.bind("<Escape>", lambda _e: self.destroy())
        try:
            start = ff.parse_time(var.get()) if var.get().strip() else 0.0
        except ValueError:
            start = 0.0
        start = min(float(self.slider.cget("to")), max(0.0, framestep.snap(start, self._fps)))
        self.preview.load(path, dur, start)
        self.pos.set(start)
        self._moved()
        self.slider.focus_set()
        with contextlib.suppress(tk.TclError):
            self.grab_set()

    def _build_controls(self) -> None:
        """Step buttons, the time, Cancel and Use, and the frame-step keys."""
        clr = _clr()
        bar = tk.Frame(self, bg=clr["bg"])
        bar.pack(fill="x", padx=px(12), pady=px(6))
        for label, frames, seconds in (("◀◀", 0, -1), ("◀", -1, 0), ("▶", 1, 0), ("▶▶", 0, 1)):
            tk.Button(
                bar,
                text=label,
                relief="flat",
                width=3,
                command=lambda f=frames, s=seconds: framestep.step(self.slider, f, s),
            ).pack(side="left")
        self.time_lbl = tk.Label(
            bar, text="", bg=clr["bg"], fg=clr["accent"], font=(MONO_FONT, 10, "bold")
        )
        self.time_lbl.pack(side="left", padx=px(10))
        tk.Button(bar, text=t("btn.cancel"), relief="flat", command=self.destroy).pack(side="right")
        tk.Button(
            bar,
            text=t("preview.use_this_frame"),
            bg=clr["green"],
            fg="white",
            relief="flat",
            command=self._use,
        ).pack(side="right", padx=px(6))
        tk.Label(
            self,
            text=t("preview.keys_and_one_frame_with_shift_one"),
            bg=clr["bg"],
            fg=clr["fgdim"],
            font=(UI_FONT, 8),
        ).pack(pady=px(0, 8))
        for key, frames, seconds in (
            ("<comma>", -1, 0),
            ("<period>", 1, 0),
            ("<less>", 0, -1),
            ("<semicolon>", 0, -1),
            ("<greater>", 0, 1),
            ("<colon>", 0, 1),
        ):
            self.bind(key, lambda _e, f=frames, s=seconds: framestep.step(self.slider, f, s))

    def _moved(self) -> None:
        at = framestep.snap(float(self.pos.get()), self._fps)
        self.time_lbl.config(
            text=t("preview.at_frame_at2", at=ff.format_time(at), at2=round(at * self._fps) + 1)
        )
        self.preview.show(at)

    def _use(self) -> None:
        self._var.set(self._fmt(framestep.snap(float(self.pos.get()), self._fps)))
        self.destroy()


# ─────────────────────────────────────────────────────────────────────────────
#  The Output section at the foot of a page
# ─────────────────────────────────────────────────────────────────────────────


def output_box(parent: tk.Misc) -> tk.LabelFrame:
    """The page's "Output" box, packed; output_section / save_section fill it
    the usual way, a page with output options of its own fills it itself."""
    frame = tk.LabelFrame(
        parent, text=f"  {t_or('section.output', 'Output')}  ", padx=px(12), pady=px(8)
    )
    frame.pack(fill="x", padx=px(20), pady=px(6))
    return frame


def output_section(
    parent: tk.Misc,
    label: str,
    codecs: tuple[str, ...],
    *,
    show_ten_bit: bool = True,
    kind: str = "video",
    ext: str | Callable[[], str] = ".mp4",
    suggest: Callable[[], str] | None = None,
) -> tuple[EncoderPanel, SaveRow]:
    """The "Output" box: an encoder choice (*codecs*) above where the result
    is saved.  The box itself is ``row.master``, for pages that add to it."""
    frame = output_box(parent)
    encoder = EncoderPanel(frame, codecs=codecs, show_ten_bit=show_ten_bit)
    encoder.pack(anchor="w")
    row = SaveRow(frame, label, kind=kind, ext=ext, suggest=suggest)
    row.pack(fill="x", pady=px(8, 0))
    return encoder, row


def save_section(
    parent: tk.Misc,
    label: str,
    *,
    kind: str = "video",
    ext: str | Callable[[], str] = ".mp4",
    suggest: Callable[[], str] | None = None,
) -> SaveRow:
    """The "Output" box for a page with no encoder: just where the result is saved."""
    row = SaveRow(output_box(parent), label, kind=kind, ext=ext, suggest=suggest)
    row.pack(fill="x")
    return row


_T = TypeVar("_T")


def surprise_button(header: tk.Misc, command: Callable[[], None]) -> tk.Button:
    """ "🎲 Surprise me" at the right of a page's header (*header*: what
    make_header returns); *command* picks something at random."""
    btn = tk.Button(
        header.master,
        text=t_or("common.surprise_me", "🎲  Surprise me"),
        command=command,
        cursor="hand2",
        relief="flat",
    )
    btn.pack(side="right", anchor="center", before=header)
    return btn


def pick_other(options: Sequence[_T], current: _T | None = None) -> _T:
    """A random one of *options*, not *current* when there's anything else."""
    import random

    others = [o for o in options if o != current] or list(options)
    return random.choice(others)


def surprise_choice(header: tk.Misc, combo: ttk.Combobox, skip: Sequence[str] = ()) -> tk.Button:
    """ "🎲 Surprise me" (see :func:`surprise_button`) picking one of *combo*'s
    choices at random - never one in *skip* - as if it had been chosen by hand."""

    def pick() -> None:
        values = [str(v) for v in combo_values(combo) if str(v) not in skip]
        if values:
            combo.set(pick_other(values, combo.get()))
            combo.event_generate("<<ComboboxSelected>>")

    return surprise_button(header, pick)


def side_by_side(parent: tk.Misc) -> tk.PanedWindow:
    """Two panes side by side with a line to drag between them, filling *parent*.
    It asks for a set width: left to add up its panes, it can keep asking for the
    size they were last stretched to and push the page wider than the window."""
    paned = tk.PanedWindow(
        parent, orient="horizontal", sashwidth=px(6), bg="#AAAAAA", width=px(900)
    )
    paned.pack(fill="both", expand=True, padx=px(10), pady=px(8))
    return paned


class FlowBar(tk.Frame):
    """A row of buttons that wraps onto more rows when it doesn't fit - in a
    narrow window, or a language with longer words.  Make each button with
    this bar as its parent, then :meth:`add` it."""

    def __init__(self, parent: tk.Misc, gap: int = 2) -> None:
        super().__init__(parent)
        self._items: list[tk.Widget] = []
        self._gap = px(gap)
        self._laid_out_for = -1
        self.bind("<Configure>", lambda _e: self._reflow())

    def add(self, widget: tk.Widget) -> tk.Widget:
        self._items.append(widget)
        self._laid_out_for = -1
        self.after_idle(self._reflow)
        return widget

    def _reflow(self) -> None:
        if not self.winfo_exists():
            return
        width = self.winfo_width()
        if width <= 1:  # not shown yet: one row, as wide as it needs
            width = sum(w.winfo_reqwidth() + self._gap for w in self._items)
        if width == self._laid_out_for:
            return
        self._laid_out_for = width
        x = y = row_h = 0
        for w in self._items:
            ww, wh = w.winfo_reqwidth(), w.winfo_reqheight()
            if x and x + ww > width:
                x, y = 0, y + row_h + self._gap
                row_h = 0
            w.place(x=x, y=y)
            x += ww + self._gap
            row_h = max(row_h, wh)
        self.configure(height=y + row_h)
