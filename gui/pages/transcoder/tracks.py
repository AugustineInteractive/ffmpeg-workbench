"""gui/pages/transcoder/tracks.py - Tracks & Remux

Change what's inside a file without re-encoding (seconds, no quality loss):
keep, drop and reorder its tracks, set each one's language, title and
default/forced flags, add audio or subtitles from other files (with a
delay), save any single track as its own file, and move everything into
MKV, MP4, MOV or WebM - with a plain warning for whatever the chosen
container can't hold.  One tick per language keeps or leaves out all the
sound and subtitles in it at once.  See core/remux.py.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import ffmpeg as ff
from core import remux
from core.i18n import Labels, t, t_or
from core.tools import ToolId
from gui.kit import dialogs
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import BooleanVar, StringVar

CONTAINERS = Labels(
    "tracks.containers",
    {
        "mkv": "MKV - holds everything",
        "mp4": "MP4 - plays everywhere",
        "mov": "MOV - Apple / editing",
        "webm": "WebM - web",
    },
)


def _not_set() -> str:
    return t_or("tracks.not_set", "(not set)")


def lang_choices() -> list[str]:
    return [f"{name} ({code})" if code else _not_set() for code, name in remux.LANGUAGES]


def lang_label(code: str) -> str:
    name = remux.LANGUAGE_NAMES.get(code)
    return f"{name} ({code})" if name and code else (code or _not_set())


def lang_code(text: str) -> str:
    text = text.strip()
    if not text or text in (remux.LANGUAGE_NAMES[""], _not_set()):
        return ""
    if text.endswith(")") and "(" in text:
        return text[text.rindex("(") + 1 : -1].strip()
    by_name = {name.lower(): code for code, name in remux.LANGUAGES if code}
    return by_name.get(text.lower(), text.lower()[:8])


class LanguageTicks(QObject):
    """ "Languages: [x] English (eng) [x] Spanish (spa) ..." - one tick per language the
    file's sound and subtitles are in; unticking one leaves out every track in it."""

    page_part = True
    changed = Signal()

    def __init__(self, plan: Callable[[], remux.Plan], on_change: Callable[[], object]) -> None:
        super().__init__()
        self._plan = plan
        self._on_change = on_change
        self._ticks: list[dict[str, Any]] = []
        self._hint = ""

    def sync(self) -> None:
        """Show the languages of the tracks now, ticked while any of their tracks is kept."""
        plan = self._plan()
        codes = remux.languages(plan.tracks)
        self._ticks = [
            {"code": c, "label": lang_label(c), "kept": plan.language_kept(c)} for c in codes
        ]
        self._hint = t("tracks.untick_a_language") if codes else t("tracks.no_languages")
        self.changed.emit()

    def kept(self, code: str) -> bool:
        return any(tick["kept"] for tick in self._ticks if tick["code"] == code)

    def _g_ticks(self) -> list[dict[str, Any]]:
        return self._ticks

    def _g_hint(self) -> str:
        return self._hint

    ticks = Property("QVariantList", _g_ticks, notify=changed)  # type: ignore[assignment]
    hint = Property(str, _g_hint, notify=changed)  # type: ignore[assignment]

    @Slot(str, bool)
    def toggle(self, code: str, keep: bool) -> None:
        self._plan().set_language_kept(code, keep)
        self._on_change()


class TracksRemuxPage(Page):
    TOOL = ToolId.TRACKS_AND_REMUX

    rowsChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.plan = remux.Plan()
        self._editing = False
        self._edit_index: int | None = None  # the track whose values the editor shows
        self._selection: int | None = None
        self._notes = ""
        self.src_row = FileBox(on_change=self._source_changed)
        self.lang_var = StringVar()
        self.title_var = StringVar()
        self.default_var = BooleanVar()
        self.forced_var = BooleanVar()
        self.languages = LanguageTicks(lambda: self.plan, self._update_rows)
        self.container_var = StringVar(CONTAINERS["mkv"])
        self.chapters_var = BooleanVar(True)
        self.file_title = StringVar()
        self.out_row = SaveBox(ext=".mkv", suggest=self._suggest)
        self.container_var.trace_add("write", lambda *_: self._container_changed())
        for var in (self.default_var, self.forced_var):
            var.trace_add("write", lambda *_: self.apply_edit())
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _row(self, i: int, tr: remux.Track) -> dict[str, Any]:
        flags = ", ".join(f for f, on in (("default", tr.default), ("forced", tr.forced)) if on)
        src = (
            os.path.basename(self.plan.inputs[tr.source])
            if tr.source < len(self.plan.inputs)
            else ""
        )
        if tr.delay:
            src += f" (+{tr.delay:g}s)"
        what = tr.codec.upper() if len(tr.codec) <= 5 else tr.codec
        return {
            "keep": tr.keep,
            "kind": tr.kind.capitalize(),
            "what": f"{what} · {tr.details}" if tr.details else what,
            "lang": lang_label(tr.language) if tr.language else "",
            "title": tr.title,
            "flags": flags,
            "from": src,
            "selected": i == self._selection,
        }

    def _g_rows(self) -> list[dict[str, Any]]:
        return [self._row(i, tr) for i, tr in enumerate(self.plan.tracks)]

    def _g_selected(self) -> int:
        return -1 if self._selection is None else self._selection

    def _g_notes(self) -> str:
        return self._notes

    def _g_containers(self) -> list[str]:
        return list(CONTAINERS.values())

    def _g_languages(self) -> list[str]:
        return lang_choices()

    rows = Property("QVariantList", _g_rows, notify=rowsChanged)  # type: ignore[assignment]
    selected = Property(int, _g_selected, notify=rowsChanged)  # type: ignore[assignment]
    notes = Property(str, _g_notes, notify=rowsChanged)  # type: ignore[assignment]
    containerChoices = Property("QVariantList", _g_containers, constant=True)  # type: ignore[assignment]
    languageChoices = Property("QVariantList", _g_languages, constant=True)  # type: ignore[assignment]

    # ── Files ─────────────────────────────────────────────────────────
    def load_file(self, path: str) -> bool:
        self.src_row.set(path)
        self._source_changed(path)
        return True

    def _source_changed(self, path: str) -> None:
        if (
            not path
            or not os.path.isfile(path)
            or (self.plan.inputs and self.plan.inputs[0] == path)
        ):
            return
        self._edit_index = None  # the editor's values belong to the old file
        try:
            self.plan.load(path)
        except ff.ProbeError as exc:
            self.log_line(t("tracks.can_t_read_path_exc", path=os.path.basename(path), exc=exc))
            return
        ext = os.path.splitext(path)[1].lower().lstrip(".")
        self.container_var.set(CONTAINERS.get("mp4" if ext == "m4v" else ext, CONTAINERS["mkv"]))
        self.out_row.set(self._suggest())
        self._refresh(select=0)

    def _container(self) -> str:
        return next((k for k, v in CONTAINERS.items() if v == self.container_var.get()), "mkv")

    def _suggest(self) -> str:
        src = self.plan.inputs[0] if self.plan.inputs else self.src_row.path
        return self.suggest_output(src, "remux", "." + self._container()) if src else ""

    def _container_changed(self) -> None:
        out = self.out_row.path
        if out:
            self.out_row.set(os.path.splitext(out)[0] + "." + self._container())
        self._update_notes()

    # ── Track list ────────────────────────────────────────────────────
    def _refresh(self, select: int | None = None) -> None:
        """After loading, moving or adding tracks: the list again, *select* selected."""
        sel = self._selection if select is None else select
        self._edit_index = None
        self._selection = None
        if sel is not None and 0 <= sel < len(self.plan.tracks):
            self.select(sel)
        self._update_rows()

    def _update_rows(self) -> None:
        self._update_notes()

    def _update_notes(self) -> None:
        self.languages.sync()
        probs = remux.problems(self.plan.tracks, self._container())
        self._notes = "\n".join(
            f"Track {self.plan.tracks.index(tr) + 1}: {why}" for tr, why in probs
        )
        self.rowsChanged.emit()

    @Slot(int)
    def select(self, i: int) -> None:
        """Row *i* chosen: the editor shows its language, title and flags."""
        if not 0 <= i < len(self.plan.tracks) or i == self._edit_index:
            return
        self.apply_edit()  # an edit not yet saved belongs to the previous track
        self._selection = i
        tr = self.plan.tracks[i]
        self._editing = True
        self.lang_var.set(lang_label(tr.language) if tr.language else _not_set())
        self.title_var.set(tr.title)
        self.default_var.set(tr.default)
        self.forced_var.set(tr.forced)
        self._editing = False
        self._edit_index = i
        self.rowsChanged.emit()

    @Slot()
    def apply_edit(self) -> None:
        """Save the editor's values into the track they were loaded from."""
        i = self._edit_index
        if i is None or self._editing or i >= len(self.plan.tracks):
            return
        tr = self.plan.tracks[i]
        tr.language = lang_code(self.lang_var.get())
        tr.title = self.title_var.get().strip()
        if self.default_var.get() and not tr.default:
            self.plan.set_default(i)  # only one default per kind
        tr.default = bool(self.default_var.get())
        tr.forced = bool(self.forced_var.get())
        self._update_rows()

    @Slot()
    def toggle_keep(self, i: int | None = None) -> None:
        i = self._selection if i is None else i
        if i is not None and 0 <= i < len(self.plan.tracks):
            self.plan.tracks[i].keep = not self.plan.tracks[i].keep
            self._update_rows()

    @Slot(int)
    def keepRow(self, i: int) -> None:
        self.toggle_keep(i)

    @Slot(int)
    def move(self, step: int) -> None:
        i = self._selection
        if i is not None:
            self.apply_edit()
            self._refresh(select=self.plan.move(i, step))

    @Slot()
    def add_track_file(self) -> None:
        if not self.plan.inputs:
            dialogs.showwarning(t("tracks.tracks"), t("tracks.choose_the_main_file_first"))
            return
        path = dialogs.ask_open("media", title=t("tracks.audio_or_subtitle_file_to_add"))
        if path:
            self.add_file(path)

    def add_file(self, path: str, delay: float = 0.0, language: str = "") -> None:
        self.apply_edit()
        try:
            added = self.plan.add_file(path, delay=delay, language=language)
        except (ValueError, ff.ProbeError) as exc:
            dialogs.showwarning(t("tracks.tracks"), str(exc))
            return
        self.log_line(
            t("tracks.added_added_track_s_from_path", added=len(added), path=os.path.basename(path))
        )
        self._refresh(select=len(self.plan.tracks) - 1)

    @Slot()
    def save_track(self) -> None:
        i = self._selection
        if i is None:
            dialogs.showwarning(t("tracks.tracks"), t("tracks.select_a_track_first"))
            return
        tr = self.plan.tracks[i]
        base = os.path.splitext(self.plan.inputs[tr.source])[0]
        suggestion = (
            f"{base}.track{tr.index}"
            + (f".{tr.language}" if tr.language else "")
            + remux.extract_ext(tr)
        )
        out = dialogs.ask_save(suggestion, kind="media", defaultextension=remux.extract_ext(tr))
        if out:
            self.extract(i, out)

    def extract(self, i: int, out: str) -> None:
        tr = self.plan.tracks[i]
        final = self.confirm_output(out, [self.plan.inputs[tr.source]])
        if not final:
            return
        cmd = remux.extract_command(self.plan.inputs[tr.source], tr, final)
        self.log_line(
            t("tracks.saving_describe_final", describe=tr.describe(), final=os.path.basename(final))
        )
        self.run_ffmpeg(
            cmd,
            on_done=lambda rc: self.show_result(rc, final),
            output=final,
            inputs=list(self.plan.inputs),
            name="Save track",
        )

    # ── Remux ─────────────────────────────────────────────────────────
    def _render(self) -> None:
        if not self.plan.inputs:
            dialogs.showwarning(t("common.warning"), t("common.no_input"))
            return
        self.apply_edit()
        out = self.out_row.path or self._suggest()
        if os.path.splitext(out)[1].lower().lstrip(".") != self._container():
            out = os.path.splitext(out)[0] + "." + self._container()
        out = self.confirm_output(out, list(self.plan.inputs))
        if not out:
            return
        self.out_row.set(out)
        title = self.file_title.get().strip() or None
        try:
            cmd, notes = remux.remux_command(
                self.plan.inputs,
                self.plan.tracks,
                out,
                keep_chapters=self.chapters_var.get(),
                title=title,
            )
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        for n in notes:
            self.log_line(n)
        info = ff.try_probe(self.plan.inputs[0])
        self.run_ffmpeg(
            cmd,
            on_done=lambda rc: self.show_result(rc, out),
            duration=info.duration if info else None,
            output=out,
            inputs=list(self.plan.inputs),
            name="Remux",
        )
