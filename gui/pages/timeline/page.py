"""gui/pages/timeline/page.py - Timeline Editor: the page, holding its parts (see
the package's docstring) and doing what the window asks of it."""

from __future__ import annotations

import os
from collections.abc import Callable

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import hotkeys
from core import timeline as tl
from core.i18n import t, t_or
from core.timeline_files import FRAME_RATES, SIZES, autosave_path
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import Page, SaveBox
from gui.kit.var import StringVar
from gui.pages.timeline import looks
from gui.pages.timeline.editing import Edits
from gui.pages.timeline.files import ProjectFiles
from gui.pages.timeline.inspector import Inspector
from gui.pages.timeline.media_bin import MediaBin
from gui.pages.timeline.playback import Playback
from gui.pages.timeline.session import Session
from gui.pages.timeline.stills import FrameSaver
from gui.pages.timeline.tracks import Tracks

looks.register()  # the clips' insides (ClipFill), for the page's QML


class TimelineEditorPage(Page):
    TOOL = ToolId.TIMELINE_EDITOR
    accepted_kinds = ("media", "image", "timeline")

    nameChanged = Signal()
    restoreChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._name = ""
        self._offer_restore = os.path.isfile(autosave_path())
        self.session = Session(self._replaced, self._named)
        self.media: list[str] = []
        self.size_var = StringVar("1920x1080")
        self.fps_var = StringVar("30")
        self.canvas = Tracks(
            self.session.project, changed=self._canvas_changed, before_edit=self.session.snapshot
        )
        self.player = Playback(lambda: self.project, self.canvas)
        self.edits = Edits(
            self.session, self.player, self.canvas, picture=(self.size_var, self.fps_var)
        )
        self.bin = MediaBin(self.media, self.edits.place_later)
        self.edits.bin = self.bin
        self.inspector = Inspector(edit=self.edits.edit_clip, here=lambda: self.canvas.playhead)
        self.edits.inspector = self.inspector
        self.files = ProjectFiles(
            self.session,
            picture=(self.size_var, self.fps_var),
            media=lambda: self.media,
            add_to_bin=self.edits.add_to_bin,
            say=self.log_line,
            offer=self._offer,
        )
        self.stills = FrameSaver(
            project=lambda: self.project,
            playhead=lambda: self.canvas.playhead,
            folder=self.player.work_folder,
            say=self.log_line,
        )
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9", "prores"))
        self.out_row = SaveBox(suggest=self._suggest)
        self.size_var.trace_add("write", lambda *_: self.edits.format_changed())
        self.fps_var.trace_add("write", lambda *_: self.edits.format_changed())
        self.main_action = self._render
        self.session.show_name()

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

    def _canvas_changed(self, what: str) -> None:
        self.edits.canvas_changed(what)

    def _named(self, text: str) -> None:
        if text != self._name:
            self._name = text
            self.nameChanged.emit()

    def _offer(self, on: bool) -> None:
        self._offer_restore = on
        self.restoreChanged.emit()

    # ── what the window asks of a page ──────────────────────────────────────
    def hotkey_actions(self) -> dict[str, Callable[[], object]]:
        """This tool's own hotkeys (core/hotkeys.py "timeline.*")."""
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

    def _buttons(self) -> dict[str, Callable[[], object]]:
        """What the page's own buttons do, by name (besides the hotkeys')."""
        e, f = self.edits, self.files
        return {
            **self.hotkey_actions(),
            "open": f.open_project,
            "save_frame": self.stills.save,
            "restore": f.restore,
            "discard": f.discard_autosave,
            "track_overlay": lambda: e.add_track("overlay"),
            "track_text": lambda: e.add_track("text"),
            "track_music": lambda: e.add_track("audio"),
            "start": lambda: self.seek(0.0),
        }

    @Slot(str)
    def act(self, name: str) -> None:
        """A toolbar button: *name* is its action (see :meth:`_buttons`)."""
        action = self._buttons().get(name)
        if action is not None:
            action()

    @Slot(str, result=str)
    def tip(self, name: str) -> str:
        """What toolbar button *name* does, with its key ("Undo  (Ctrl+Z)")."""
        aid = f"timeline.{name}"
        if not any(a.id == aid for a in hotkeys.in_scope("timeline")):
            return ""
        keys = hotkeys.keys_of(aid)
        return hotkeys.label(aid) + (f"  ({keys[0]})" if keys else "")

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
        (sent by Auto Highlights)."""
        self.edits.take_clips(src, ranges)

    def transport(self) -> TimelineEditorPage:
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

    def on_show(self) -> None:
        self.player.schedule_frame()

    def on_hide(self) -> None:
        super().on_hide()
        self.player.stop()

    def on_app_closing(self) -> None:
        """The app is closing: keep an unsaved project safe now, not in a moment."""
        self.player.stop()
        self.session.keep_safe()

    # ── what QML reads ───────────────────────────────────────────────────────
    def _g_name(self) -> str:
        return self._name

    def _g_restore(self) -> bool:
        return self._offer_restore

    def _g_sizes(self) -> list[str]:
        return list(SIZES)

    def _g_rates(self) -> list[str]:
        return list(FRAME_RATES)

    projectName = Property(str, _g_name, notify=nameChanged)  # type: ignore[assignment]
    restoreOffered = Property(bool, _g_restore, notify=restoreChanged)  # type: ignore[assignment]
    sizeChoices = Property("QVariantList", _g_sizes, constant=True)  # type: ignore[assignment]
    rateChoices = Property("QVariantList", _g_rates, constant=True)  # type: ignore[assignment]

    # ── rendering ───────────────────────────────────────────────────────────
    def _suggest(self) -> str:
        first = next((c.path for tr in self.project.tracks for c in tr.clips if c.path), "")
        return self.suggest_output(first, "timeline", ".mp4") if first else ""

    def render_cmd(self, out: str) -> tuple[list[str], float]:
        """The export: every track, the whole length, encoded as chosen."""
        container = common.container_of(out)
        venc = self.encoder.video_encode(container)
        return tl.export_cmd(self.project, out, venc, container, self.player.work_folder())

    def _render(self) -> None:
        if self.project.duration <= 0:
            dialogs.showwarning(
                t("common.warning"),
                t_or("timeline.nothing_yet", "Put some clips on the timeline first."),
            )
            return
        missing = self.project.missing()
        if missing:
            dialogs.showwarning(
                t("common.warning"),
                t_or("timeline.missing", "These files are missing:\n{files}").format(
                    files="\n".join(missing)
                ),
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
            on_done=lambda rc: self.show_result(rc, out),
            duration=duration,
            output=out,
            inputs=sources,
            name="Timeline Editor",
        )


__all__ = ["QObject", "TimelineEditorPage"]
