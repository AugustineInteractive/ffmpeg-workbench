"""gui/pages/social/chapter_markers/page.py - Chapter Markers

Build a list of chapter timestamps and titles, then export them in the format a
video description uses, or as subtitles, WebVTT or JSON, or write them into the
video itself.

  • Load a video and scrub through it (the frame is shown) to find chapter points
  • "Mark Here" stamps the current position (or press i)
  • Edit chapters in the list (double-click), move, remove, clear
  • Import from SRT or plain-text chapter files, or from the video's own chapters
  • Checks the rules description chapters must follow (≥3 chapters, first at 0:00)
"""

from __future__ import annotations

import os

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core import filters as fl
from core.i18n import t, t_or
from core.ops import chapters as cm
from core.ops.chapters import Chapter, fmt_yt, parse_chapter_text, youtube_issues
from core.ops.shared import chapters_cmd
from core.paths import temp_dir
from core.tools import ToolId
from gui.kit import dialogs
from gui.kit.page import FileBox, Page
from gui.kit.preview import Preview
from gui.kit.time_fields import seconds_text
from gui.kit.var import BooleanVar, StringVar
from gui.pages.social.chapter_markers.export import ExportBox, Scrubber


class ChapterMarkersPage(Page):
    TOOL = ToolId.CHAPTER_MARKERS
    listChanged = Signal()
    sourceChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.file_path = ""
        self._duration = 0.0
        self.chapters: list[Chapter] = []
        self._own: list[tuple[float, str]] = []  # the chapters the video already has
        self._selected = -1
        self._dur_text = ""
        self.src_var = StringVar()
        self.video_row = FileBox(self.src_var, on_change=lambda _p: self._src_typed())
        self.preview = Preview(480, 270)
        self.scrub = Scrubber(lambda: self._duration)
        self.new_title_var = StringVar(t_or("chapter_markers.sample.chapter", "Chapter"))
        self.autonumber_var = BooleanVar(True)
        self.prefix_var = StringVar(t_or("chapter_markers.sample.chapter", "Chapter"))
        self.export = ExportBox(lambda: self.chapters, lambda: self._duration)
        self.scrub.pos_var.trace_add("write", lambda *_: self.preview.show(self.scrub.position))
        self.prefix_var.trace_add("write", lambda *_: self._refresh_tree())

    # what the QML shows ────────────────────────────────────────────────────
    def _g_rows(self) -> list[dict[str, str]]:
        return [
            {"time": fmt_yt(c.time), "seconds": seconds_text(c.time), "title": c.title}
            for c in self.chapters
        ]

    def _g_count(self) -> str:
        n = len(self.chapters)
        return t("chapter_markers.n_chapter_value", n=n, value="s" if n != 1 else "")

    def _g_issues(self) -> list[str]:
        return youtube_issues(self.chapters, self._duration)

    def _g_text(self) -> str:
        return "".join(f"{fmt_yt(c.time)} {c.title}\n" for c in self.chapters)

    def _g_selected(self) -> int:
        return self._selected

    def _s_selected(self, i: int) -> None:
        if i != self._selected:
            self._selected = i
            self.listChanged.emit()

    def _g_dur(self) -> str:
        return self._dur_text

    chapterRows = Property("QVariantList", _g_rows, notify=listChanged)  # type: ignore[assignment]
    countText = Property(str, _g_count, notify=listChanged)  # type: ignore[assignment]
    issues = Property("QVariantList", _g_issues, notify=listChanged)  # type: ignore[assignment]
    descriptionText = Property(str, _g_text, notify=listChanged)  # type: ignore[assignment]
    selected = Property(int, _g_selected, _s_selected, notify=listChanged)  # type: ignore[assignment]
    durationText = Property(str, _g_dur, notify=sourceChanged)  # type: ignore[assignment]

    # ── the video ───────────────────────────────────────────────────────────
    def load_file(self, path: str) -> bool:
        """Drag and drop / File > Open."""
        self.src_var.set(path)
        self._src_typed(force=True)
        return True

    def _src_typed(self, force: bool = False) -> None:
        p = self.src_var.get().strip()
        if not (p and os.path.isfile(p) and (force or p != self.file_path)):
            return
        info = ff.try_probe(p)
        self.file_path = p
        self._duration = info.duration if info else 0.0
        self._own = cm.from_video(info) if info else []
        m, sec = divmod(int(self._duration), 60)
        text = f"{m}m {sec}s"
        if self._own and not self.chapters:  # a fresh list starts from the video's own
            self._merge(self._own)
            text += "  ·  " + t("chapter_markers.n_read_from_the_video", n=len(self._own))
        self._dur_text = text
        self.preview.load(p, self._duration, 0.0)
        self.scrub.refresh()
        self.sourceChanged.emit()
        self.listChanged.emit()

    # ── adding ──────────────────────────────────────────────────────────────
    def mark_in(self) -> None:
        """i: a chapter starts at the position shown."""
        self.markHere()

    @Slot()
    def markHere(self) -> None:
        secs = self.scrub.position
        title = self.new_title_var.get().strip()
        prefix = self.prefix_var.get().strip() or "Chapter"
        auto = self.autonumber_var.get() and (not title or title == prefix)
        self._add_chapter(secs, title or prefix, auto=auto)

    @Slot()
    def addAtZero(self) -> None:
        self._add_chapter(0.0, "Intro")

    def _add_chapter(self, ts: float, title: str, auto: bool = False) -> None:
        if any(abs(c.time - ts) < 0.5 for c in self.chapters):  # no duplicate timestamps
            dialogs.showwarning(
                t("common.warning"),
                t("chapter_markers.a_chapter_already_exists_near_ts", ts=fmt_yt(ts)),
            )
            return
        self.chapters.append(Chapter(ts, title, auto))
        self.chapters.sort(key=lambda x: x.time)
        self._refresh_tree()

    def _refresh_tree(self) -> None:
        prefix = self.prefix_var.get().strip() or "Chapter"
        for i, c in enumerate(self.chapters, 1):
            if c.auto:
                c.title = f"{prefix} {i}"
        if self._selected >= len(self.chapters):
            self._selected = len(self.chapters) - 1
        self.listChanged.emit()

    # ── the list ────────────────────────────────────────────────────────────
    @Slot(int, str, str, result=bool)
    def editChapter(self, index: int, time_text: str, title: str) -> bool:
        """Chapter *index* given a new time and title (False, said why, if the time
        isn't one)."""
        if not 0 <= index < len(self.chapters):
            return False
        c = self.chapters[index]
        try:
            c.time = ff.parse_time(time_text)
        except ValueError:
            dialogs.showerror(
                t("common.error"), t("chapter_markers.enter_a_valid_number_for_timestamp")
            )
            return False
        c.auto = False
        c.title = title.strip()
        self.chapters.sort(key=lambda x: x.time)
        self._selected = self.chapters.index(c)
        self._refresh_tree()
        return True

    @Slot()
    def removeSelected(self) -> None:
        if 0 <= self._selected < len(self.chapters):
            del self.chapters[self._selected]
            self._refresh_tree()

    @Slot()
    def moveUp(self) -> None:
        i = self._selected
        if not 0 < i < len(self.chapters):
            return
        self.chapters[i], self.chapters[i - 1] = self.chapters[i - 1], self.chapters[i]
        self._selected = i - 1
        self._refresh_tree()

    @Slot()
    def moveDown(self) -> None:
        i = self._selected
        if not 0 <= i < len(self.chapters) - 1:
            return
        self.chapters[i], self.chapters[i + 1] = self.chapters[i + 1], self.chapters[i]
        self._selected = i + 1
        self._refresh_tree()

    @Slot()
    def clearAll(self) -> None:
        if dialogs.askyesno(t("msg.clear_title"), t("msg.remove_all_chapters")):
            self.chapters.clear()
            self._refresh_tree()

    @Slot()
    def importSrt(self) -> None:
        p = dialogs.ask_open("subtitle")
        if not p:
            return
        try:
            with open(p, encoding="utf-8-sig", errors="replace") as f:
                content = f.read()
        except OSError as exc:
            dialogs.showerror(t("common.error"), str(exc))
            return
        found = parse_chapter_text(content)
        if not found:
            dialogs.showwarning(
                t("common.warning"), t("chapter_markers.no_chapter_times_found_in_that_file")
            )
            return
        self._merge(found)

    def _merge(self, found: list[tuple[float, str]]) -> None:
        """*found* (seconds, title) added to the list, leaving out any within half
        a second of one already there; an untitled one is numbered."""
        prefix = self.prefix_var.get().strip() or "Chapter"
        for secs, title in found:
            if not any(abs(c.time - secs) < 0.5 for c in self.chapters):
                self.chapters.append(Chapter(secs, title or prefix, auto=not title))
        self.chapters.sort(key=lambda x: x.time)
        self._refresh_tree()

    @Slot()
    def fromVideo(self) -> None:
        """The chapters the video already has, added to the list."""
        if not self.file_path:
            dialogs.showwarning(t("common.warning"), t("common.no_input"))
            return
        if not self._own:
            dialogs.showinfo(
                t("tab.chapter_markers"), t("chapter_markers.this_video_has_no_chapters")
            )
            return
        self._merge(self._own)

    # ── into the video ──────────────────────────────────────────────────────
    @Slot()
    def embed(self) -> None:
        """Write the chapters into a copy of the video (lossless remux)."""
        src = self.src_var.get().strip()
        if not src or not os.path.isfile(src):
            dialogs.showwarning(t("common.warning"), t("common.no_input"))
            return
        if not self.chapters:
            dialogs.showwarning(t("common.warning"), t("chapter_markers.add_some_chapters_first"))
            return
        ext = os.path.splitext(src)[1].lower()
        if ext not in (".mp4", ".m4v", ".mov", ".mkv"):
            ext = ".mkv"
        out = self.confirm_output(self.suggest_output(src, "chapters", ext), [src], default_ext=ext)
        if not out:
            return
        dur = self._duration or ff.duration_of(src)
        chaps = cm.spans(self.chapters, dur)
        meta = fl.write_ffmetadata(os.path.join(temp_dir("chapters_"), "meta.txt"), chapters=chaps)
        self.run_ffmpeg(
            chapters_cmd(src, meta, out),
            on_done=lambda rc: self.show_result(rc, out),
            duration=dur,
            output=out,
            inputs=[src],
            name="Embed chapters",
        )
