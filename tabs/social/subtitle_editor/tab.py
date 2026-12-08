"""Subtitle Editor: the page - the subtitle file and its video, the list of
lines (cue_list.py), the chosen line (line_box.py), moving lines (shift_box.py)
and the preview (preview.py) joined up; opening, saving, undo and redo.

The edits themselves are core/ops/subedit.py; reading and writing the files
core/subdoc.py."""

from __future__ import annotations

import functools
import os
import tkinter as tk
from collections.abc import Callable, Sequence
from tkinter import messagebox

from core import ffmpeg as ff
from core import subdoc, tasks
from core.errors import InputError
from core.i18n import Labels, t
from core.ops import subedit as se
from core.scaling import px
from core.subdoc import SubDoc, SubFormat
from tabs.base_tab import CLR, BaseTab
from tabs.kit import dialogs
from tabs.kit.contracts import ScrubTransport, Transport
from tabs.kit.time_fields import MomentPicker
from tabs.social.subtitle_editor.cue_list import CueList
from tabs.social.subtitle_editor.line_box import LineBox
from tabs.social.subtitle_editor.preview import SubPreview
from tabs.social.subtitle_editor.shift_box import ShiftBox
from tabs.widgets import FileRow, FlowBar, open_folder_button, scroll_body

#: an edit: the document -> the new one, and the rows to choose after it
Edit = Callable[[SubDoc], tuple[SubDoc, list[int]]]

ACTIONS = Labels(
    "subtitle_editor.actions",
    {
        "add_line": "➕ Add line",
        "split": "✂ Split",
        "join": "🔗 Join",
        "delete": "🗑 Delete",
        "undo": "↶ Undo",
        "redo": "↷ Redo",
    },
)


class SubtitleEditorTab(BaseTab):
    """Open a subtitle file beside its video, fix its lines, save it back."""

    accepted_kinds = ("subtitle", "video")

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.history: se.History | None = None
        self.opened: se.Opened | None = None  # None: a new file, not saved yet
        self._video = ""
        self._seeked_to = -1.0  # where choosing a line put the preview
        self._build_ui()

    # ── What the window may ask (tabs/kit/contracts.py) ──────────────
    def transport(self) -> Transport | None:
        return ScrubTransport(self.preview.slider, lambda: self.preview.duration)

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
        if dialogs.kind_of(path) == "video":
            self.video_row.set(path)
            self.video_row.flush()
            return True
        return False

    def take_subtitles(self, video: str, subtitles: str) -> None:
        """Edit *subtitles* beside *video* (handed over by Auto Subtitles)."""
        self.load_file(video)
        self.load_file(subtitles)

    def may_close(self) -> bool:
        """Unsaved changes: offer to save them (False: the person chose to stay)."""
        h = self.history
        self.line.flush()
        if h is None or not h.unsaved:
            return True
        name = os.path.basename(self.opened.path) if self.opened else t("subtitle_editor.new_file")
        answer = messagebox.askyesnocancel(
            t("subtitle_editor.unsaved_title"),
            t("subtitle_editor.unsaved_question", name=name),
            parent=self,
        )
        if answer is None:
            return False
        return self.save() if answer else True

    def on_app_closing(self) -> None:
        self.preview.close()

    # ── Building ─────────────────────────────────────────────────────
    def _build_ui(self) -> None:
        self.make_header(self, t("tab.subtitle_editor"), t("subtitle_editor.subtitle"), icon="📝")
        body = scroll_body(self)
        self.sub_row = FileRow(
            body, t("subtitle_editor.subtitles"), kind="subtitle", on_change=self._subs_chosen
        )
        self.sub_row.pack(fill="x", padx=px(20), pady=px(10, 2))
        self.video_row = FileRow(
            body, t("subtitle_editor.video"), kind="video", on_change=self._video_chosen
        )
        self.video_row.pack(fill="x", padx=px(20), pady=px(2))
        main = tk.Frame(body)
        main.pack(fill="both", expand=True, padx=px(20), pady=px(6))
        main.columnconfigure(0, weight=1)
        self.lines = CueList(main, self._selected)
        self.lines.frame.grid(row=0, column=0, sticky="nsew")
        self.preview = SubPreview(main, self.play_line)
        self.preview.frame.grid(row=0, column=1, rowspan=2, sticky="n", padx=px(12, 0))
        self._build_actions(main)
        self.line = LineBox(
            main,
            source=lambda: self._video or None,
            here=lambda: self.preview.position if self.preview.has_video else None,
            on_times=self._times_typed,
            on_text=self._text_typed,
        )
        self.line.box.grid(row=2, column=0, sticky="ew", pady=px(6, 0))
        for key, action in (("<Control-z>", self.undo), ("<Control-y>", self.redo)):
            self.line.words.bind(key, functools.partial(self._key, action))
        self.line.words.bind("<Control-Z>", functools.partial(self._key, self.redo))
        self.shift = ShiftBox(main, self._shift)
        self.shift.box.grid(row=2, column=1, sticky="new", padx=px(12, 0), pady=px(6, 0))
        self._build_save(body)
        self._update()

    def _build_actions(self, main: tk.Frame) -> None:
        bar = FlowBar(main)
        bar.grid(row=1, column=0, sticky="ew", pady=px(4, 0))
        self.buttons: dict[str, tk.Button] = {}
        actions = self.hotkey_actions()
        for key, label in ACTIONS.items():
            btn = tk.Button(bar, text=label, relief="flat", cursor="hand2")
            btn.configure(command=actions[key])
            self.buttons[key] = btn
            bar.add(btn)

    def _build_save(self, body: tk.Frame) -> None:
        row = tk.Frame(body)
        row.pack(fill="x", padx=px(20), pady=px(8))
        self.btn_render = self.make_render_btn(row, t("subtitle_editor.save"), self.save, width=14)
        self.btn_render.pack(side="left")
        self.save_as_btn = tk.Button(
            row, text=t("subtitle_editor.save_as"), relief="flat", cursor="hand2"
        )
        self.save_as_btn.configure(command=self.save_as)
        self.save_as_btn.pack(side="left", padx=px(8))
        open_folder_button(row, lambda: self.sub_row.path).pack(side="left")
        self.status = tk.Label(row, text="", fg=CLR["fgdim"], anchor="w", justify="left")
        self.status.pack(side="left", fill="x", expand=True, padx=px(8))
        self.status.bind(  # a long line (in German, say) wraps in the room it has
            "<Configure>", lambda e: self.status.configure(wraplength=max(1, e.width)), add="+"
        )

    @staticmethod
    def _key(action: Callable[[], object], _event: tk.Event) -> str:
        action()
        return "break"

    # ── Opening ──────────────────────────────────────────────────────
    def _subs_chosen(self, path: str) -> None:
        if self.opened is not None and os.path.abspath(path) == os.path.abspath(self.opened.path):
            return
        if not self.may_close():
            self.sub_row.set(self.opened.path if self.opened else "")
            return
        try:
            loaded = subdoc.read(path)
        except InputError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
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
            return
        self._video = path
        c = self._chosen_cue()
        self.preview.load(path, info.duration, se.preview_moment(c) if c else 0.0)
        if self.history is None:
            subs = se.subtitles_beside(path)
            if subs:
                self.load_file(subs)
        self._update()

    # ── Showing the document ─────────────────────────────────────────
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
        h = self.history
        rows = self.lines.selected()
        usable = {
            "add_line": h is not None or bool(self._video),
            "split": len(rows) == 1,
            "join": bool(rows),
            "delete": bool(rows),
            "undo": h is not None and h.can_undo,
            "redo": h is not None and h.can_redo,
        }
        for key, on in usable.items():
            self.buttons[key].configure(state="normal" if on else "disabled")
        saving = "normal" if h is not None else "disabled"
        self.btn_render.configure(state=saving)
        self.save_as_btn.configure(state=saving)
        self.status.config(text=self._status_text())

    def _status_text(self) -> str:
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

    # ── Editing ──────────────────────────────────────────────────────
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

    def _time_here(self, picker: MomentPicker) -> None:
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
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        self._commit(doc, select)

    def add_line(self) -> None:
        if self.history is None and self._video:  # subtitles for a video that has none yet
            self.history, self.opened = se.History(SubDoc(SubFormat.SRT)), None
        rows = self.lines.selected()
        self._edit(functools.partial(_added, rows[-1] if rows else None))
        if self.line.row is not None:
            self.line.words.focus_set()

    def delete_lines(self) -> None:
        rows = self.lines.selected()
        if rows:
            self._edit(functools.partial(_deleted, rows))

    def split_line(self) -> None:
        rows = self.lines.selected()
        if len(rows) == 1:  # at the preview's moment, if the person moved it there
            moved = self.preview.has_video and abs(self.preview.position - self._seeked_to) > 1e-3
            at = round(self.preview.position * 1000) if moved else None
            self._edit(functools.partial(_split, rows[0], at))

    def join_lines(self) -> None:
        rows = self.lines.selected()
        if rows:
            self._edit(functools.partial(_joined, rows))

    def _shift(self, by: int, scope: str) -> None:
        self._edit(functools.partial(_shifted, scope, self.lines.selected(), by))

    def undo(self) -> None:
        self.line.flush()
        if self.history is not None and self.history.undo():
            self._show()

    def redo(self) -> None:
        self.line.flush()
        if self.history is not None and self.history.redo():
            self._show()

    def play_line(self) -> None:
        c = self._chosen_cue()
        if c is not None:
            self.preview.play(c.start / 1000, c.end / 1000)

    # ── Saving ───────────────────────────────────────────────────────
    def save(self) -> bool:
        """Save to the file it came from (a new one: Save As).  True when saved."""
        self.line.flush()
        if self.history is None:
            return False
        if self.opened is None:
            return self.save_as()
        return self._write(self.opened.path, self.opened.form)

    def save_as(self) -> bool:
        """Save under another name - in the format its extension names."""
        self.line.flush()
        if self.history is None:
            return False
        fmt = self.history.doc.fmt
        start = self.opened.path if self.opened else os.path.splitext(self._video)[0] + ".srt"
        path = dialogs.ask_save(
            start, kind="subtitle", defaultextension=f".{fmt.value}", parent=self
        )
        form = self.opened.form if self.opened else subdoc.TextForm()
        return bool(path) and self._write(path, form)

    def _write(self, path: str, form: subdoc.TextForm) -> bool:
        h = self.history
        assert h is not None
        try:
            doc, opened = se.save_to(h.doc, path, form)
        except InputError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return False
        if doc is not h.doc:  # another format: a new start (undo can't cross it)
            self.history = h = se.History(doc)
            self.lines.clear()
        h.mark_saved()
        self.opened = opened
        self.sub_row.set(path)
        self._show(reload=True)
        if opened.form.encoding != form.encoding:
            messagebox.showinfo(
                t("subtitle_editor.saved_as_utf8_title"),
                t("subtitle_editor.saved_as_utf8", encoding=form.encoding),
                parent=self,
            )
        return True


# ── The edits, as the page asks for them (rows chosen after each) ─────────────


def _added(after: int | None, doc: SubDoc) -> tuple[SubDoc, list[int]]:
    new, row = se.add_after(doc, after)
    return new, [row]


def _deleted(rows: list[int], doc: SubDoc) -> tuple[SubDoc, list[int]]:
    new = se.delete(doc, rows)
    return new, [min(rows[0], len(new.cues) - 1)] if new.cues else []


def _split(row: int, at: int | None, doc: SubDoc) -> tuple[SubDoc, list[int]]:
    return se.split(doc, row, at), [row]


def _joined(rows: list[int], doc: SubDoc) -> tuple[SubDoc, list[int]]:
    new, row = se.join(doc, rows)
    return new, [row]


def _shifted(scope: str, rows: list[int], by: int, doc: SubDoc) -> tuple[SubDoc, list[int]]:
    moving = se.rows_to_shift(scope, rows, len(doc.cues))
    return se.shift(doc, moving, by), rows
