"""gui/pages/visuals/scopes/check.py - Video Scopes' "Check the whole video" box

Runs through the whole video measuring its levels (core/ops/scopes.py), then
lists every stretch with blown highlights, a very dark picture or levels
outside broadcast range; picking one moves the scopes there.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import ffmpeg as ff
from core import tasks, ui
from core.i18n import Labels, t
from core.ops import scopes as sc

ISSUES = Labels(
    "scopes.issues",
    {
        sc.Issue.BLOWN: "Blown highlights",
        sc.Issue.DARK: "Very dark",
        sc.Issue.ILLEGAL: "Outside broadcast range",
    },
)


class LevelsCheck(QObject):
    """The box: a button, what it's doing, and the list of what it found.

    *source* gives the video and its length (None when there isn't one: the page
    has said why); *jump* moves the page's scopes to a time in seconds."""

    page_part = True
    changed = Signal()

    def __init__(
        self,
        source: Callable[[], tuple[str, float] | None],
        jump: Callable[[float], object],
    ) -> None:
        super().__init__()
        self._source = source
        self._jump = jump
        self._stop = False
        self._status = t("scopes.check_hint")
        self.running = False
        self.findings: list[sc.Finding] = []

    # QML ───────────────────────────────────────────────────────────────────
    def _g_running(self) -> bool:
        return self.running

    def _g_status(self) -> str:
        return self._status

    def _g_rows(self) -> list[dict[str, object]]:
        return [
            {
                "span": f"{ff.format_time(f.start, ms_digits=1)} – "
                f"{ff.format_time(f.end, ms_digits=1)}",
                "issue": ISSUES[f.issue],
                "kind": str(f.issue),
            }
            for f in self.findings
        ]

    busy = Property(bool, _g_running, notify=changed)  # type: ignore[assignment]
    status = Property(str, _g_status, notify=changed)  # type: ignore[assignment]
    rows = Property("QVariantList", _g_rows, notify=changed)  # type: ignore[assignment]

    @Slot(int)
    def pick(self, row: int) -> None:
        if 0 <= row < len(self.findings):
            self._jump(self.findings[row].start)

    @Slot()
    def toggle(self) -> None:
        """Start the check, or stop the one running."""
        if self.running:
            self._stop = True
            return
        found = self._source()
        if found is None:
            return
        src, duration = found
        self.running, self._stop = True, False
        self.findings = []
        self._say(t("scopes.check_running", pct=0))
        tasks.submit(
            lambda: self._work(src, duration),
            on_done=self._done,
            on_error=self._failed,
            name="ScopesLevelsCheck",
        )

    # the check ──────────────────────────────────────────────────────────────
    def _say(self, text: str) -> None:
        self._status = text
        self.changed.emit()

    def _work(self, src: str, duration: float) -> tuple[ff.RunResult, list[sc.Finding]]:
        check = sc.LevelsCheck()
        res = ff.run(
            sc.check_cmd(src),
            duration=duration,
            on_line=check.feed,
            on_progress=self._progress,
            cancel=lambda: self._stop,
        )
        return res, check.findings()

    def _progress(self, p: ff.Progress) -> None:
        if p.percent is not None:
            ui.call_soon(self._show_progress, int(p.percent))

    def _show_progress(self, pct: int) -> None:
        if self.running:
            self._say(t("scopes.check_running", pct=pct))

    def _finish(self, text: str) -> None:
        self.running = False
        self._say(text)

    def _failed(self, error: BaseException) -> None:
        self._finish(t("scopes.check_failed", error=error))

    def _done(self, result: tuple[ff.RunResult, list[sc.Finding]]) -> None:
        res, findings = result
        if res.cancelled:
            self._finish(t("scopes.check_stopped"))
            return
        if res.returncode != 0:
            self._finish(t("scopes.check_failed", error=ff.summarize_error(res.log_tail)))
            return
        self.findings = findings
        self._finish(
            t("scopes.check_found", count=len(findings)) if findings else t("scopes.check_clean")
        )
