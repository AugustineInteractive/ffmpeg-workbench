"""Video Downloader: running yt-dlp - its progress lines, a blocked Tor exit
retried through fresh circuits, and stopping it with everything it started."""

from __future__ import annotations

import logging
import tkinter as tk
from collections import deque
from collections.abc import Callable
from functools import partial
from tkinter import ttk

from core import proc as _proc
from core.errors import ProcessError
from core.ops import youtube as yto
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.social.youtube.shared import DL_PROGRESS_RE

logger = logging.getLogger("crossfader.social.youtube")

#: (message, tag) into the page's log; a tag of "" is a plain line
Say = Callable[[str, str], object]
#: percent, size, speed, time left
Progress = Callable[[float, str, str, str], object]


class ProgressRow:
    """The progress bar and the line beside it."""

    def __init__(self, root: tk.Misc) -> None:
        row = tk.Frame(root, bg=CLR["bg"])
        row.pack(fill="x", padx=px(20), pady=px(0, 6))
        self.bar = ttk.Progressbar(row, orient="horizontal", mode="determinate", length=px(100))
        self.bar.pack(side="left", fill="x", expand=True, padx=px(0, 10))
        self.status = tk.StringVar(value="")
        tk.Label(
            row,
            textvariable=self.status,
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["orange"],
            width=38,
            anchor="w",
        ).pack(side="left")

    def show(self, pct: float, text: str) -> None:
        self.bar["value"] = pct
        self.status.set(text)

    def download(self, pct: float, size: str, speed: str, eta: str) -> None:
        self.show(pct, f"{pct:.1f}%  {size}  {speed}/s  ETA {eta}")


class Runner:
    """One yt-dlp (or FFmpeg) run at a time, from a worker thread; what it says
    goes back to the Tk thread through *widget*."""

    def __init__(self, widget: tk.Misc, say: Say, progress: ProgressRow) -> None:
        self._widget = widget
        self._say = say
        self._progress = progress
        self.active: _proc.Popen[str] | None = None
        self.cancel_requested = False

    def later(self, fn: Callable[..., object], *args: object) -> None:
        """*fn(*args)* on the Tk thread."""
        self._widget.after(0, partial(fn, *args))

    def run(
        self,
        cmd: list[str],
        url: str,
        *,
        on_line: Callable[[str], object] | None = None,
        on_progress: Progress | None = None,
        batch: bool = False,
    ) -> int:
        """Run yt-dlp to the end (call from a worker thread).  Behind a Tor proxy,
        a block (bot check, 403/429) is retried through fresh Tor circuits - as
        many as set under Settings → Network."""
        from core import network as _net

        tor = _net.tor_like_proxy(cmd)
        retries = _net.tor_retries() if tor else 0
        attempt = 0
        while True:
            rc, tail = self._run_once(
                cmd, url, on_line=on_line, on_progress=on_progress, batch=batch
            )
            if rc != 0 and tor and attempt >= retries and retries and _net.looks_blocked(tail):
                self._still_blocked(retries)
            if (
                rc == 0
                or tor is None
                or attempt >= retries
                or self.cancel_requested
                or not _net.looks_blocked(tail)
            ):
                return rc
            attempt += 1
            self.later(
                self._say,
                f"↻ The site blocked this Tor exit - trying a fresh Tor circuit ({attempt}/{retries})…",
                "warn",
            )
            cmd = yto.with_proxy(cmd, _net.fresh_circuit(tor, attempt))

    def _still_blocked(self, retries: int) -> None:
        from core import sysproxy

        hint = (
            "Tails can download directly for this session instead: Settings → Network → Tails."
            if sysproxy.special_system() == "tails"
            else "Raise the number of fresh-circuit retries, or choose another route, under Settings → "
            "Network."
        )
        self.later(
            self._say, f"The site still blocked Tor after {retries} fresh circuits. {hint}", "warn"
        )

    def _run_once(
        self,
        cmd: list[str],
        url: str,
        *,
        on_line: Callable[[str], object] | None,
        on_progress: Progress | None,
        batch: bool,
    ) -> tuple[int, list[str]]:
        """(returncode, last output lines)"""
        from core import network as _net
        from core.ytdlp import redact

        tail: deque[str] = deque(maxlen=40)
        prefix = "BATCH CMD: " if batch else "CMD: "
        self.later(self._say, prefix + " ".join(str(c) for c in redact(cmd)), "")
        try:
            proc = _proc.spawn(
                cmd,
                stdout=_proc.PIPE,
                stderr=_proc.STDOUT,
                text=True,
                bufsize=1,
                env=_net.subprocess_env(url=url),
            )
            self.active = proc
            for line in _proc.lines(proc):
                stripped = line.rstrip()
                if stripped:
                    self._line(
                        stripped, tail, on_line=on_line, on_progress=on_progress, batch=batch
                    )
            rc = proc.returncode
        except (OSError, ProcessError) as exc:
            logger.debug("_run_once: best-effort step failed", exc_info=True)
            self.later(self._say, f"⚠ yt-dlp error: {exc}", "error")
            rc = 1
        finally:
            self.active = None
        return rc, list(tail)

    def _line(
        self,
        line: str,
        tail: deque[str],
        *,
        on_line: Callable[[str], object] | None,
        on_progress: Progress | None,
        batch: bool,
    ) -> None:
        m = DL_PROGRESS_RE.search(line)
        if m and (on_progress or batch):
            pct = float(m.group(1))
            size, spd, eta = m.group(2).strip(), m.group(3).strip(), m.group(4).strip()
            if batch:
                self.later(self._progress.download, pct, "-", spd, "-")
            elif on_progress is not None:
                self.later(on_progress, pct, size, spd, eta)
            return
        tail.append(line)
        if on_line is not None:
            self.later(on_line, line)
        else:
            self.later(self._say, line, "")

    def stop(self) -> None:
        """Stop the run and every child it started - yt-dlp's FFmpeg and aria2c
        too (never our own process group: killpg() on POSIX ended the whole app)."""
        from core import ffmpeg as _ff

        proc = self.active
        if proc:
            _ff.kill_tree(proc)
