"""gui/pages/social/youtube/download.py - one download: where it's saved, the
buttons' state, and running it: copied, sound only, or the best quality
re-encoded by FFmpeg afterwards (as a queued job)."""

from __future__ import annotations

import contextlib
import logging
import os
import tempfile
from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING

from PySide6.QtCore import Property, QObject, Signal

from core import proc as _proc
from core import tasks
from core.errors import ProcessError
from core.i18n import t
from core.ops import youtube as yto
from core.queue_manager import Hooks
from gui.bridge import tidy
from gui.kit.page import SaveBox
from gui.kit.var import StringVar
from gui.pages.social.youtube.runner import ProgressRow, Runner
from gui.pages.social.youtube.shared import FFMPEG_TIME_RE, Say, downloads_folder

if TYPE_CHECKING:
    from gui.kit.page import Page
    from gui.pages.social.youtube.facts import VideoFacts
    from gui.pages.social.youtube.history import History

logger = logging.getLogger("crossfader.social.youtube")


class SaveTo(QObject):
    """The "Save to" row.  A name the app suggested is renamed for each fetched
    video; one the person typed or chose stays."""

    page_part = True

    def __init__(self) -> None:
        super().__init__()
        self.var = StringVar()
        self.where = SaveBox(self.var, kind="video", ext=".mp4")
        self.suggested = ""  # the last name the app put in the box

    def _g_box(self) -> QObject:
        return self.where

    box = Property(QObject, _g_box, constant=True)  # type: ignore[assignment]

    def suggest(self, title: str, ext: str, *, playlist: bool) -> None:
        """Name the download after the video (or the playlist's pattern)."""
        current = self.var.get().strip()
        if current and current != self.suggested:
            return
        safe = "".join(c if c.isalnum() or c in " _-." else "_" for c in title)[:64]
        if playlist:
            new = os.path.join(downloads_folder(), "%(title)s.%(ext)s")
        else:
            new = os.path.join(downloads_folder(), f"{safe.strip('_')}.{ext}")
        self.set_suggested(new)

    def set_suggested(self, path: str) -> None:
        self.var.set(path)
        self.suggested = path

    def retype(self, ext: str) -> None:
        """The file to save gets *ext*'s extension (a name pattern stays)."""
        out = self.var.get().strip()
        if not out or "%(" in out:
            return
        new = os.path.splitext(out)[0] + "." + ext
        if out == self.suggested:
            self.suggested = new
        self.var.set(new)


class Downloads(QObject):
    """Download / Cancel, and a download's run to the end."""

    page_part = True
    changed = Signal()

    def __init__(self, page: Page, *, runner: Runner, progress: ProgressRow, say: Say) -> None:
        super().__init__()
        self._page = page
        self._runner = runner
        self._progress = progress
        self._say = say
        self._busy = False
        self._text = t("youtube.download")

    def _g_busy(self) -> bool:
        return self._busy

    def _g_text(self) -> str:
        return tidy(self._text)

    running = Property(bool, _g_busy, notify=changed)  # type: ignore[assignment]
    buttonText = Property(str, _g_text, notify=changed)  # type: ignore[assignment]

    def busy(self) -> bool:
        return self._busy

    def _set(self, busy: bool, text: str) -> None:
        self._busy, self._text = busy, text
        self.changed.emit()

    def started(self) -> None:
        self._runner.cancel_requested = False
        self._set(True, t("youtube.downloading"))
        self._progress.show(0, "Starting…")

    def reset(self) -> None:
        self._set(False, t("youtube.download"))
        self._progress.show(0, "")

    # ── running one ──────────────────────────────────────────────────
    def run(
        self,
        ytdlp: str,
        url: str,
        request: yto.Request,
        out: str,
        *,
        finished: Callable[[int, str], object],
        duration: float,
    ) -> str:
        """Download *url* as *request* says to *out* (worker threads); *finished(rc,
        path)* on the window's thread.  Returns where it's saved (sound only: with
        the sound format's extension)."""
        if request.mode is yto.Mode.ENCODE:
            self._reencode(ytdlp, url, request, out, finished, duration)
            return out
        saved = out
        if request.mode is yto.Mode.AUDIO:
            saved = yto.sound_path(out, request.sound.format)
        cmd = yto.single_argv(ytdlp, url, request, saved)
        tasks.submit(partial(self.stream, cmd, url, partial(_with_path, finished, saved)))
        return saved

    def stream(self, cmd: list[str], url: str, on_done: Callable[[int], object]) -> None:
        """Worker thread: yt-dlp to the end, its lines to the log and its progress
        to the bar; *on_done(rc)* on the window's thread."""
        rc = self._runner.run(
            cmd,
            url,
            on_line=lambda s: self._say(s, ""),
            on_progress=self._progress.download,
        )
        self._runner.later(on_done, rc)

    def _reencode(
        self,
        ytdlp: str,
        url: str,
        request: yto.Request,
        out: str,
        finished: Callable[[int, str], object],
        duration: float,
    ) -> None:
        """The best quality as MKV first, then FFmpeg's encode (subtitles burned
        in when asked) as a queued job."""
        tmp = os.path.join(tempfile.gettempdir(), f"_cf_yt_tmp_{os.getpid()}.mkv")
        cmd = yto.single_argv(ytdlp, url, request, tmp)
        self._say(t("log.youtube.downloading_best_quality"), "")

        def downloaded(rc: int) -> None:
            if rc != 0:
                self._say(t("youtube.download_failed_code_rc", rc=rc), "error")
                self.reset()
                return
            self._say(t("log.youtube.re_encoding_with_ffmpeg"), "")
            self._set(True, t("youtube.encoding"))
            self._progress.show(0, "Encoding…")
            tasks.submit(partial(self._encode, ytdlp, url, request, (tmp, out), finished, duration))

        tasks.submit(partial(self.stream, cmd, url, downloaded))

    def _encode(
        self,
        ytdlp: str,
        url: str,
        request: yto.Request,
        files: tuple[str, str],
        finished: Callable[[int, str], object],
        duration: float,
    ) -> None:
        """Worker thread: the subtitles to burn in (when asked), then the encode, queued."""
        tmp, out = files
        sub = request.subtitles
        sub_path = ""
        if sub is not None and sub.burn:
            sub_path = subtitles_for_burning(ytdlp, url, sub, playlist=request.playlist)
        cmd = yto.encode_cmd(tmp, out, request.encode, sub_path)
        self._runner.later(self._queue_encode, cmd, files, finished, duration)

    def _queue_encode(
        self,
        cmd: list[str],
        files: tuple[str, str],
        finished: Callable[[int, str], object],
        total: float,
    ) -> None:
        tmp, out = files

        def work(progress_cb: Callable[[str], None], cancel_fn: Callable[[], bool]) -> int:
            return self._encode_work(cmd, total, progress_cb, cancel_fn)

        def done(_task_id: str, rc: int) -> None:
            with contextlib.suppress(OSError):
                os.remove(tmp)
            self._runner.later(finished, rc, out)

        self._page.enqueue_render(
            f"YT Encode: {os.path.basename(out)}",
            output_path=out,
            work=work,
            hooks=Hooks(on_progress=lambda _tid, line: self._say(line, ""), on_complete=done),
        )

    def _encode_work(
        self,
        cmd: list[str],
        total: float,
        progress_cb: Callable[[str], None],
        cancel_fn: Callable[[], bool],
    ) -> int:
        try:
            proc = _proc.spawn(cmd, stdout=_proc.PIPE, stderr=_proc.STDOUT, text=True, bufsize=1)
            self._runner.active = proc
            for line in _proc.lines(proc):
                if cancel_fn():
                    proc.terminate()
                    self._runner.active = None
                    return -1
                stripped = line.rstrip()
                if not stripped:
                    continue
                m = FFMPEG_TIME_RE.search(stripped)
                if m and total > 0:
                    elapsed = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
                    pct = min(100.0, (elapsed / total) * 100)
                    self._runner.later(self._encoding, pct, elapsed, total)
                else:
                    progress_cb(stripped)
            rc = proc.returncode
        except (OSError, ProcessError) as exc:
            logger.debug("_encode_work: best-effort step failed", exc_info=True)
            self._say(f"⚠ Encode error: {exc}", "error")
            rc = 1
        finally:
            self._runner.active = None
        return rc

    def _encoding(self, pct: float, elapsed: float, total: float) -> None:
        h, r = divmod(int(max(0, total - elapsed)), 3600)
        m, s = divmod(r, 60)
        self._progress.show(pct, f"Encoding {pct:.1f}%  ETA {h:02d}:{m:02d}:{s:02d}")

    def finished(self, rc: int, path: str, facts: VideoFacts, url: str, history: History) -> None:
        """A download's end: said, and kept in the history when it worked."""
        self.reset()
        if rc == 0:
            self._progress.show(100, "✔ Complete!")
            self._say(t("youtube.saved_out_path", out_path=path), "success")
            history.add(facts.title.get(), facts.duration.get(), url, path)
            self._page.show_result(0, path)
        else:
            self._progress.status.set(f"✘ Error (code {rc})")
            self._say(t("youtube.failed_code_rc", rc=rc), "error")


def _with_path(finished: Callable[[int, str], object], path: str, rc: int) -> None:
    finished(rc, path)


def subtitles_for_burning(ytdlp: str, url: str, sub: yto.Subtitles, *, playlist: bool) -> str:
    """Worker thread: the subtitles alone, into a temporary folder; their file
    ("" when none came)."""
    from core import network as _net

    tmp_dir = tempfile.mkdtemp(prefix="cf_subs_")
    cmd = yto.subtitles_only_argv(
        ytdlp,
        url,
        sub.lang,
        sub.format,
        os.path.join(tmp_dir, "sub"),
        playlist=playlist,
        auto=sub.auto,
    )
    try:
        _proc.run(cmd, timeout=30, text=False, env=_net.subprocess_env())
    except (ProcessError, OSError):
        logger.debug("subtitles_for_burning: best-effort step failed", exc_info=True)
    for fname in os.listdir(tmp_dir):
        if fname.startswith("sub") and fname.endswith(("." + sub.format, ".srt", ".vtt", ".ass")):
            return os.path.join(tmp_dir, fname)
    return ""
