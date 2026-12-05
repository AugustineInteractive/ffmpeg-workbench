"""
tabs/visuals/scopes/check.py  -  Video Scopes' "Check the whole video" box

Runs through the whole video measuring its levels (core/ops/scopes.py), then
lists every stretch with blown highlights, a very dark picture or levels
outside broadcast range; picking one moves the scopes there.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from core import ffmpeg as ff
from core import tasks, ui
from core.i18n import Labels, t
from core.ops import scopes as sc
from core.scaling import px
from tabs.base_tab import CLR, MONO_FONT, UI_FONT
from tabs.kit.tktyped import linked_scrollbar, selected_rows

ISSUES = Labels(
    "scopes.issues",
    {
        sc.Issue.BLOWN: "Blown highlights",
        sc.Issue.DARK: "Very dark",
        sc.Issue.ILLEGAL: "Outside broadcast range",
    },
)


class LevelsCheckPanel:
    """The box: a button, what it's doing, and the list of what it found.

    *source* gives the video and its length (None when there isn't one: the page
    has said why); *jump* moves the page's scopes to a time in seconds."""

    def __init__(
        self,
        parent: tk.Misc,
        source: Callable[[], tuple[str, float] | None],
        jump: Callable[[float], object],
    ) -> None:
        self._source = source
        self._jump = jump
        self._stop = False
        self.running = False
        self.findings: list[sc.Finding] = []
        self.box = tk.LabelFrame(
            parent, text=f"  {t('scopes.check_section')}  ", padx=px(12), pady=px(8)
        )
        top = tk.Frame(self.box)
        top.pack(fill="x")
        self.button = tk.Button(
            top, text=t("scopes.check_button"), cursor="hand2", command=self.toggle
        )
        self.button.pack(side="left")
        self.status = tk.Label(top, text=t("scopes.check_hint"), fg=CLR["fgdim"], anchor="w")
        self.status.pack(side="left", fill="x", expand=True, padx=px(10))
        rows = tk.Frame(self.box)
        rows.pack(fill="x", pady=px(6, 0))
        self.listbox = tk.Listbox(
            rows,
            bg=CLR["console_bg"],
            fg=CLR["console_fg"],
            font=(MONO_FONT, 9),
            height=5,
            relief="flat",
            bd=0,
            activestyle="none",
        )
        self.listbox.pack(side="left", fill="x", expand=True)
        linked_scrollbar(rows, self.listbox).pack(side="right", fill="y")
        self.listbox.bind("<<ListboxSelect>>", lambda _e: self._picked())
        tk.Label(
            self.box,
            text=t("scopes.check_explained"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
            justify="left",
            wraplength=px(780),
        ).pack(anchor="w", pady=px(4, 0))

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
        self.listbox.delete(0, tk.END)
        self.button.config(text=t("scopes.check_stop"))
        self.status.config(text=t("scopes.check_running", pct=0))
        tasks.submit(
            lambda: self._work(src, duration),
            on_done=self._done,
            on_error=self._failed,
            name="ScopesLevelsCheck",
        )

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
            self.status.config(text=t("scopes.check_running", pct=pct))

    def _finish(self, text: str) -> None:
        self.running = False
        self.button.config(text=t("scopes.check_button"))
        self.status.config(text=text)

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
        for f in findings:
            span = f"{ff.format_time(f.start, ms_digits=1)} – {ff.format_time(f.end, ms_digits=1)}"
            self.listbox.insert(tk.END, f"{span:<22}{ISSUES[f.issue]}")
        self._finish(
            t("scopes.check_found", count=len(findings)) if findings else t("scopes.check_clean")
        )

    def _picked(self) -> None:
        rows = selected_rows(self.listbox)
        if rows and rows[0] < len(self.findings):
            self._jump(self.findings[rows[0]].start)
