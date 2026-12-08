"""gui/pages/social/youtube/runner.py - running yt-dlp: its progress lines, a
blocked Tor exit retried through fresh circuits, stopping it with everything it
started; and the progress bar with the line beside it."""

from __future__ import annotations

import logging
from collections import deque
from collections.abc import Callable

from PySide6.QtCore import Property, QObject, Signal

from core import proc as _proc
from core import ui
from core.errors import ProcessError
from core.ops import youtube as yto
from gui.kit.var import StringVar
from gui.pages.social.youtube.shared import DL_PROGRESS_RE, Say

logger = logging.getLogger("crossfader.social.youtube")

#: percent, size, speed, time left
Progress = Callable[[float, str, str, str], object]


class ProgressRow(QObject):
    """The progress bar and the line beside it."""

    page_part = True
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.status = StringVar("")
        self._pct = 0.0

    def _g_value(self) -> float:
        return self._pct / 100

    def _g_status(self) -> QObject:
        return self.status

    value = Property(float, _g_value, notify=changed)  # type: ignore[assignment]
    statusVar = Property(QObject, _g_status, constant=True)  # type: ignore[assignment]

    def show(self, pct: float, text: str) -> None:
        self._pct = pct
        self.status.set(text)
        self.changed.emit()

    def download(self, pct: float, size: str, speed: str, eta: str) -> None:
        self.show(pct, f"{pct:.1f}%  {size}  {speed}/s  ETA {eta}")


class Runner:
    """One yt-dlp (or FFmpeg) run at a time, from a worker thread; what it says
    goes back to the window's thread."""

    def __init__(self, say: Say, progress: ProgressRow) -> None:
        self._say = say
        self._progress = progress
        self.active: _proc.Popen[str] | None = None
        self.cancel_requested = False

    @staticmethod
    def later(fn: Callable[..., object], *args: object) -> None:
        """*fn(*args)* on the window's thread."""
        ui.call_soon(fn, *args)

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
        too (never our own process group)."""
        from core import ffmpeg as _ff

        proc = self.active
        if proc:
            _ff.kill_tree(proc)
