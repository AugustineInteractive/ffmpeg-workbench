"""gui/pages/social/subtitle_editor/page.py - Subtitle Editor

Open an SRT, WebVTT or ASS/SSA file beside its video and fix it: the lines in
a list (number, start, end, words) beside the video with the subtitles drawn
on it at the chosen line, and edits - words, times (typed, or the moment the
preview shows), add, delete, split and join lines, move some or all of them
earlier or later - with undo and redo.  Saved back in the same format (an ASS
file keeps its styles and every line not touched), or another (Save As).

The page joins up its parts: the list (cue_list.py), the chosen line
(line_box.py), the preview and moving lines (preview.py).  The edits are
core/ops/subedit.py, the files core/subdoc.py."""

from __future__ import annotations

import functools
import os
from collections.abc import Callable, Sequence

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core import filekinds, subdoc, tasks
from core.errors import InputError
from core.i18n import t
from core.ops import subedit as se
from core.subdoc import SubDoc, SubFormat
from core.tools import ToolId
from gui.kit import dialogs
from gui.kit.page import FileBox, Page
from gui.kit.time_fields import Moment
from gui.pages.social.subtitle_editor import edits
from gui.pages.social.subtitle_editor.cue_list import CueList
from gui.pages.social.subtitle_editor.line_box import LineBox
from gui.pages.social.subtitle_editor.preview import ShiftBox, SubPreview

#: an edit: the document -> the new one, and the rows to choose after it
Edit = Callable[[SubDoc], tuple[SubDoc, list[int]]]


class SubtitleEditorPage(Page):
    """Open a subtitle file beside its video, fix its lines, save it back."""

    TOOL = ToolId.SUBTITLE_EDITOR
    accepted_kinds = ("subtitle", "video")
    stateChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.history: se.History | None = None
        self.opened: se.Opened | None = None  # None: a new file, not saved yet
        self._video = ""
        self._seeked_to = -1.0  # where choosing a line put the preview
        self.sub_row = FileBox(kind="subtitle", on_change=self._subs_chosen)
        self.video_row = FileBox(kind="video", on_change=self._video_chosen)
        self.lines = CueList(self._selected)
        self.preview = SubPreview()
        self.line = LineBox(
            source=lambda: self._video or None,
            here=lambda: self.preview.position if self.preview.has_video else None,
            on_times=self._times_typed,
            on_text=self._text_typed,
        )
        self.shift = ShiftBox(self._shift)
        self.main_action = self.save

    # ── what the QML shows ───────────────────────────────────────────
    def _g_usable(self) -> dict[str, bool]:
        h = self.history
        rows = self.lines.selected()
        return {
            "add_line": h is not None or bool(self._video),
            "split": len(rows) == 1,
            "join": bool(rows),
            "delete": bool(rows),
            "undo": h is not None and h.can_undo,
            "redo": h is not None and h.can_redo,
            "save": h is not None,
            "play": self.preview.has_video and self.line.row is not None,
        }

    def _g_status(self) -> str:
        return self.status_text()

    usable = Property("QVariantMap", _g_usable, notify=stateChanged)  # type: ignore[assignment]
    status = Property(str, _g_status, notify=stateChanged)  # type: ignore[assignment]

    # ── what the window may ask ──────────────────────────────────────
    def hotkey_actions(self) -> dict[str, Callable[[], object]]:
        """This tool's own hotkeys (core/hotkeys.py)."""
        return {
            "play": self.play_line,
            "undo": self.undo,
            "redo": self.redo,
            "add_line": self.add_line,
            "split": self.split_line,
            "join": self.join_lines,
            "delete": self.delete_lines,
        }

    def mark_in(self) -> None:
        """I: the chosen line starts at the moment the preview shows."""
        self._time_here(self.line.start)

    def mark_out(self) -> None:
        """O: the chosen line ends at the moment the preview shows."""
        self._time_here(self.line.end)

    def load_file(self, path: str) -> bool:
        if subdoc.format_of(path) is not None:
            self.sub_row.set(path)
            self.sub_row.flush()
            return True
        if filekinds.kind_of(path) == "video":
            self.video_row.set(path)
            self.video_row.flush()
            return True
        return False

    def take_subtitles(self, video: str, subtitles: str) -> None:
        """Edit *subtitles* beside *video* (handed over by Auto Subtitles, the Hard-Subber)."""
        self.load_file(video)
        self.load_file(subtitles)

    def may_close(self) -> bool:
        """Unsaved changes: offer to save them (False: the person chose to stay)."""
        h = self.history
        self.line.flush()
        if h is None or not h.unsaved:
            return True
        name = os.path.basename(self.opened.path) if self.opened else t("subtitle_editor.new_file")
        answer = dialogs.askyesnocancel(
            t("subtitle_editor.unsaved_title"), t("subtitle_editor.unsaved_question", name=name)
        )
        if answer is None:
            return False
        return self.save() if answer else True

    def on_app_closing(self) -> None:
        self.preview.close()

    def on_hide(self) -> None:
        self.line.flush()
        self.preview.view.stop()

    # ── opening ──────────────────────────────────────────────────────
    def _subs_chosen(self, path: str) -> None:
        if self.opened is not None and os.path.abspath(path) == os.path.abspath(self.opened.path):
            return
        if not self.may_close():
            self.sub_row.set(self.opened.path if self.opened else "")
            return
        try:
            loaded = subdoc.read(path)
        except InputError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        self.history, self.opened = se.History(loaded.doc), se.Opened(path, loaded.form)
        self.lines.clear()
        self._show([0] if loaded.doc.cues else [])
        if not self.video_row.path:
            video = se.video_beside(path)
            if video:
                self.load_file(video)

    def _video_chosen(self, path: str) -> None:
        tasks.submit(
            functools.partial(ff.try_probe, path),
            on_done=functools.partial(self._video_probed, path),
            name="SubtitleEditorProbe",
        )

    def _video_probed(self, path: str, info: ff.MediaInfo | None) -> None:
        if path != self.video_row.path:
            return  # another one was chosen meanwhile
        if info is None or not info.has_video:
            self._video = ""
            self.preview.unusable(t("subtitle_editor.no_picture"))
            self._update()
            return
        self._video = path
        c = self._chosen_cue()
        at = se.preview_moment(c) if c else 0.0
        self.preview.load(path, info.duration, at, info.require_video().fps)
        if self.history is not None:
            self.preview.show_doc(self.history.doc)
        else:
            subs = se.subtitles_beside(path)
            if subs:
                self.load_file(subs)
        self._update()

    # ── showing the document ─────────────────────────────────────────
    def _chosen_cue(self) -> subdoc.Cue | None:
        h, row = self.history, self.line.row
        if h is None or row is None or row >= len(h.doc.cues):
            return None
        return h.doc.cues[row]

    def _show(self, select: Sequence[int] | None = None, *, reload: bool = True) -> None:
        """Show the document now: the list (*select* chosen), the chosen line
        (again, when *reload*: not while it is being typed), the preview."""
        h = self.history
        if h is None:
            return
        doc = h.doc
        rows = list(select) if select is not None else self.lines.selected()
        self.lines.fill(doc, se.overlapping(doc), [min(r, len(doc.cues) - 1) for r in rows])
        if reload:
            self._selected(force=True)
        else:
            self.line.show_length(self._chosen_cue())
        self.preview.show_doc(doc)
        self._update()

    def _selected(self, *, force: bool = False) -> None:
        """The chosen lines changed (*force*: or the chosen line itself)."""
        self.line.flush()  # what was typed belongs to the line shown until now
        h = self.history
        rows = self.lines.selected()
        row = rows[0] if rows and h is not None and rows[0] < len(h.doc.cues) else None
        c = h.doc.cues[row] if h is not None and row is not None else None
        if force or row != self.line.row:
            self.line.show(row, c)
        if c is not None:
            self._seeked_to = se.preview_moment(c)
            self.preview.seek(self._seeked_to)
        self._update()

    def _update(self) -> None:
        """The buttons that can be used now, and what the status line says."""
        self.stateChanged.emit()

    def status_text(self) -> str:
        h = self.history
        if h is None:
            return t("subtitle_editor.open_a_file")
        name = os.path.basename(self.opened.path) if self.opened else t("subtitle_editor.new_file")
        n = len(h.doc.cues)
        lines = t("subtitle_editor.one_line") if n == 1 else t("subtitle_editor.n_lines", n=n)
        parts = [name, lines]
        overlaps = len(se.overlapping(h.doc))
        if overlaps:
            parts.append(t("subtitle_editor.n_overlap", n=overlaps))
        if h.unsaved:
            parts.append(t("subtitle_editor.not_saved"))
        return "  ·  ".join(parts)

    # ── editing ──────────────────────────────────────────────────────
    def _commit(
        self, doc: SubDoc, select: Sequence[int] | None = None, *, tag: object = None
    ) -> None:
        h = self.history
        if h is not None and h.change(doc, tag):
            self._show(select, reload=tag is None)

    def _times_typed(self) -> None:
        h, row = self.history, self.line.row
        if h is None or row is None:
            return
        try:
            start, end = self.line.times()
            doc = se.set_times(h.doc, row, start, end)
        except ValueError as exc:  # InputError is one too
            self.line.say(str(exc))
            return
        self.line.say("")
        self._commit(doc, tag=("times", row))

    def _text_typed(self) -> None:
        h, row = self.history, self.line.row
        if h is not None and row is not None:
            self._commit(se.set_text(h.doc, row, self.line.text()), tag=("text", row))

    def _time_here(self, picker: Moment) -> None:
        if self.line.row is None or not self.preview.has_video:
            return
        picker.set(self.preview.position)
        self.line.flush()

    def _edit(self, edit: Edit) -> None:
        """Make *edit* to the document (changes still being typed first)."""
        self.line.flush()
        h = self.history
        if h is None:
            return
        h.end_typing()
        try:
            doc, select = edit(h.doc)
        except InputError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        self._commit(doc, select)

    @Slot()
    def add_line(self) -> None:
        if self.history is None and self._video:  # subtitles for a video that has none yet
            self.history, self.opened = se.History(SubDoc(SubFormat.SRT)), None
        rows = self.lines.selected()
        self._edit(functools.partial(edits.added, rows[-1] if rows else None))

    @Slot()
    def delete_lines(self) -> None:
        rows = self.lines.selected()
        if rows:
            self._edit(functools.partial(edits.deleted, rows))

    @Slot()
    def split_line(self) -> None:
        rows = self.lines.selected()
        if len(rows) == 1:  # at the preview's moment, if the person moved it there
            moved = self.preview.has_video and abs(self.preview.position - self._seeked_to) > 1e-3
            at = round(self.preview.position * 1000) if moved else None
            self._edit(functools.partial(edits.split, rows[0], at))

    @Slot()
    def join_lines(self) -> None:
        rows = self.lines.selected()
        if rows:
            self._edit(functools.partial(edits.joined, rows))

    def _shift(self, by: int, scope: str) -> None:
        self._edit(functools.partial(edits.shifted, scope, self.lines.selected(), by))

    @Slot()
    def undo(self) -> None:
        self.line.flush()
        if self.history is not None and self.history.undo():
            self._show()

    @Slot()
    def redo(self) -> None:
        self.line.flush()
        if self.history is not None and self.history.redo():
            self._show()

    @Slot()
    def play_line(self) -> None:
        c = self._chosen_cue()
        if c is not None:
            self.preview.play(c.start / 1000, c.end / 1000)

    # ── saving ───────────────────────────────────────────────────────
    @Slot(result=bool)
    def save(self) -> bool:
        """Save to the file it came from (a new one: Save As).  True when saved."""
        self.line.flush()
        if self.history is None:
            return False
        if self.opened is None:
            return self.save_as()
        return self._write(self.opened.path, self.opened.form)

    @Slot(result=bool)
    def save_as(self) -> bool:
        """Save under another name - in the format its extension names."""
        self.line.flush()
        if self.history is None:
            return False
        fmt = self.history.doc.fmt
        start = self.opened.path if self.opened else os.path.splitext(self._video)[0] + ".srt"
        path = dialogs.ask_save(start, kind="subtitle", defaultextension=f".{fmt.value}")
        form = self.opened.form if self.opened else subdoc.TextForm()
        return bool(path) and self._write(path, form)

    def _write(self, path: str, form: subdoc.TextForm) -> bool:
        h = self.history
        if h is None:
            return False
        try:
            doc, opened = se.save_to(h.doc, path, form)
        except InputError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return False
        if doc is not h.doc:  # another format: a new start (undo can't cross it)
            self.history = h = se.History(doc)
            self.lines.clear()
        h.mark_saved()
        self.opened = opened
        self.sub_row.set(path)
        self._show(reload=True)
        if opened.form.encoding != form.encoding:
            dialogs.showinfo(
                t("subtitle_editor.saved_as_utf8_title"),
                t("subtitle_editor.saved_as_utf8", encoding=form.encoding),
            )
        return True

    @Slot()
    def showFolder(self) -> None:
        self.openFolder(self.sub_row.path)
