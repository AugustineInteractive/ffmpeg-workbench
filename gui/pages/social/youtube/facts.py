"""gui/pages/social/youtube/facts.py - the "Video info" box: the thumbnail, the
video's title, length, channel and views, the live badge, and Save thumbnail."""

from __future__ import annotations

import http.client
import logging
import os
from functools import partial
from typing import Any

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot

from core import proc as _proc
from core import tasks, ui
from core.i18n import t
from core.ops import youtube as yto
from core.paths import temp_dir
from gui.kit import dialogs
from gui.kit.var import StringVar
from gui.pages.social.youtube.shared import Say, fmt_dur

logger = logging.getLogger("crossfader.social.youtube")

#: the thumbnail as made for the box (pixels)
THUMB_SIZE = (512, 288)


class VideoFacts(QObject):
    """What a fetched link is.  *say* writes to the page's log (from any thread)."""

    page_part = True
    pictureChanged = Signal()

    def __init__(self, say: Say) -> None:
        super().__init__()
        self._say = say
        self._bytes = b""
        self._picture = ""  # the thumbnail's file, as made for the box
        self._message = "…"
        self._made = 0
        self._work: str | None = None
        self.title = StringVar("-")
        self.duration = StringVar("-")
        self.channel = StringVar("-")
        self.views = StringVar("-")
        self.live = StringVar("")

    def _g_vars(self) -> dict[str, QObject]:
        return {
            "title": self.title,
            "duration": self.duration,
            "channel": self.channel,
            "views": self.views,
            "live": self.live,
        }

    def _g_picture(self) -> str:
        return QUrl.fromLocalFile(self._picture).toString() if self._picture else ""

    def _g_message(self) -> str:
        return self._message

    factVars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    picture = Property(str, _g_picture, notify=pictureChanged)  # type: ignore[assignment]
    message = Property(str, _g_message, notify=pictureChanged)  # type: ignore[assignment]

    def show(self, info: dict[str, Any]) -> bool:
        """Show *info*'s facts; True for a live stream."""
        views = info.get("view_count")
        self.title.set(info.get("title") or "Unknown")
        self.duration.set(fmt_dur(info.get("duration") or 0))
        self.channel.set(info.get("uploader") or info.get("channel") or "-")
        self.views.set(f"{views:,}" if isinstance(views, int) else "-")
        is_live = bool(info.get("is_live"))
        self.live.set("⏺ LIVE" if is_live else "")
        return is_live

    # ── the thumbnail ────────────────────────────────────────────────
    def load_thumbnail(self, thumb_url: str) -> None:
        """Worker thread: fetch the thumbnail (through the app's network settings)
        and let FFmpeg fit it to the box."""
        from core import network as _net

        try:
            with _net.urlopen(thumb_url, timeout=12, headers={"User-Agent": "Mozilla/5.0"}) as resp:
                data = resp.read()
            self._bytes = data
            res = _proc.run(
                yto.thumbnail_preview_cmd(*THUMB_SIZE), timeout=20, text=False, input=data
            )
            if res.returncode != 0 or not res.stdout:
                raise RuntimeError(
                    (res.stderr or b"").decode("utf-8", "replace").strip()[-80:] or "decode failed"
                )
            ui.call_soon(self._set_picture, res.stdout)
        except (OSError, ValueError, http.client.HTTPException, RuntimeError) as exc:
            logger.debug("load_thumbnail: best-effort step failed", exc_info=True)
            err = str(exc) or type(exc).__name__
            ui.call_soon(self._set_message, f"Thumbnail failed:\n{err[:80]}")
            self._say(f"⚠ Thumbnail load error: {err}", "warn")

    def fetch_thumbnail(self, thumb_url: str) -> None:
        tasks.submit(partial(self.load_thumbnail, thumb_url))

    def _set_picture(self, png: bytes) -> None:
        if self._work is None:
            self._work = temp_dir("downloader_thumbs_")
        self._made += 1
        path = os.path.join(self._work, f"thumb{self._made}.png")
        with open(path, "wb") as fh:
            fh.write(png)
        old, self._picture, self._message = self._picture, path, ""
        self.pictureChanged.emit()
        if old and os.path.exists(old):
            os.remove(old)

    def _set_message(self, msg: str) -> None:
        self._picture, self._message = "", msg
        self.pictureChanged.emit()

    def has_picture(self) -> bool:
        return bool(self._picture)

    @Slot()
    def save_thumbnail(self) -> None:
        if not self._picture or not self._bytes:
            dialogs.showwarning(t("common.warning"), t("youtube.fetch_video_info_first"))
            return
        p = dialogs.ask_save("thumbnail.png", kind="image", defaultextension=".png")
        if not p:
            return
        res = _proc.run(yto.thumbnail_save_cmd(p), timeout=30, text=False, input=self._bytes)
        if res.returncode == 0 and os.path.isfile(p):
            self._say(t("youtube.thumbnail_saved_p", p=p), "success")
        else:
            dialogs.showerror(
                t("common.error"),
                "Could not save the thumbnail:\n"
                + (res.stderr or b"").decode("utf-8", "replace")[-300:],
            )
