"""gui/versions.py - the FFmpeg and yt-dlp in use, shown in the status bar.

FFmpeg is pinned (it ships with the app), so it is only described.  yt-dlp has
to keep up with the sites it downloads from: when the Video Downloader opens
(``Shell.set_ytdlp_status``), its version is compared with the latest release
and, with automatic update checks on, a newer one is installed in the background
(verified, then swapped in) - once a session, and only over a yt-dlp the app put
there itself.  Otherwise the status bar offers the update.  The downloader's
token plugin (core/bgutil.py) is updated with yt-dlp, or checked by itself when
yt-dlp is up to date.  Every check runs on a worker; only results reach QML."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import bgutil, proc, tasks, ui, updater
from core.ffmpeg import version_of
from core.hardware import find_binary
from core.i18n import t, t_or
from gui.kit import dialogs


def version_tuple(version: str | None) -> tuple[int, ...] | None:
    """'9.0.2' / '2026.10.26' -> (9, 0, 2) / (2026, 10, 26); None if not a release."""
    m = re.match(r"^v?(\d+(?:\.\d+)+)", str(version or "").strip())
    return tuple(int(x) for x in m.group(1).split(".")) if m else None


@dataclass(frozen=True, slots=True)
class FfmpegInUse:
    path: str | None
    version: str | None = None
    bundled: bool = True


def describe_ffmpeg() -> FfmpegInUse:
    path = find_binary("ffmpeg")
    if not path:
        return FfmpegInUse(None)
    return FfmpegInUse(path, version_of(path), updater.is_app_managed(path))


def ytdlp_version(path: str) -> str:
    return proc.run([path, "--version"], timeout=60).stdout.strip()


class Versions(QObject):
    """QML: ``App.versions.ffmpegText`` ... (tone: "", "ok", "warn", "bad")."""

    changed = Signal()

    def __init__(self, set_status: Callable[[str, str], object]) -> None:
        super().__init__()
        self._set_status = set_status
        self._ffmpeg = FfmpegInUse(None)
        self._ff_text, self._ff_tone = t("app.status.ffmpeg_checking"), ""
        self._yt_text, self._yt_tone, self._yt_shown, self._yt_clickable = "", "", False, False
        self._ytdlp_path: str | None = None
        self._ytdlp_local: str | None = None
        self._ytdlp_latest: str | None = None
        self._auto_tried = False
        self._installing = False

    def _ff_text_get(self) -> str:
        return self._ff_text

    def _ff_tone_get(self) -> str:
        return self._ff_tone

    def _yt_text_get(self) -> str:
        return self._yt_text

    def _yt_tone_get(self) -> str:
        return self._yt_tone

    def _yt_shown_get(self) -> bool:
        return self._yt_shown

    def _yt_click_get(self) -> bool:
        return self._yt_clickable

    ffmpegText = Property(str, _ff_text_get, notify=changed)  # type: ignore[assignment]
    ffmpegTone = Property(str, _ff_tone_get, notify=changed)  # type: ignore[assignment]
    ytdlpText = Property(str, _yt_text_get, notify=changed)  # type: ignore[assignment]
    ytdlpTone = Property(str, _yt_tone_get, notify=changed)  # type: ignore[assignment]
    ytdlpShown = Property(bool, _yt_shown_get, notify=changed)  # type: ignore[assignment]
    ytdlpClickable = Property(bool, _yt_click_get, notify=changed)  # type: ignore[assignment]

    # ── FFmpeg ───────────────────────────────────────────────────────────────
    def check_ffmpeg(self) -> None:
        tasks.submit(describe_ffmpeg, on_done=self._show_ffmpeg, name="ffmpeg version")

    def _show_ffmpeg(self, found: FfmpegInUse) -> None:
        self._ffmpeg = found
        if found.path is None:
            self._ff_text, self._ff_tone = t("app.status.ffmpeg_missing_click_install"), "bad"
        else:
            where = "bundled" if found.bundled else "your own copy"
            self._ff_text = t("versions.ffmpeg_version_where", version=found.version, where=where)
            self._ff_tone = ""
        self.changed.emit()

    @Slot()
    def explainFfmpeg(self) -> None:
        found = self._ffmpeg
        path = found.path or "not found"
        if found.bundled:
            msg = (
                f"This app ships FFmpeg {found.version or ''}, the build every tool is tested with. It is "
                "updated together with the app, so a new FFmpeg can never break a tool.\n\n"
                f"In use: {path}"
            )
        else:
            msg = (
                f"A different FFmpeg ({found.version or 'unknown version'}) is in use:\n{path}\n\n"
                "Tools are tested with the bundled FFmpeg; choose 'Bundled' under Settings › FFmpeg "
                "if something doesn't work."
            )
        dialogs.showinfo(t("adv.tab.ffmpeg"), msg)

    # ── yt-dlp ───────────────────────────────────────────────────────────────
    def set_ytdlp(self, version: str, path: str, force: bool = False) -> None:
        """The Video Downloader found yt-dlp (*force*: the person asked, so check for
        a newer one even with automatic checks off)."""
        self._ytdlp_path, self._ytdlp_local = path, version
        self._yt_text, self._yt_tone, self._yt_shown = (
            t("versions.yt_dlp_version_checking", version=version),
            "",
            True,
        )
        self.changed.emit()
        tasks.submit(
            partial(updater.latest_ytdlp_release, force=force),
            on_done=partial(self._compared, version),
            name="yt-dlp latest",
        )

    def _automatic(self, newer: bool) -> None:
        if self._auto_tried or not updater.checks_enabled():
            return
        self._auto_tried = True
        if newer and updater.replaceable(self._ytdlp_path):
            self._start_install()
            return
        tasks.submit(
            partial(bgutil.auto_update, bgutil.logger.info),
            on_done=self._plugin_updated,
            name="plugin update",
        )

    def _plugin_updated(self, installed: bool) -> None:
        if installed:
            found = bgutil.locate()
            version = found.version if found is not None else ""
            self._set_status(
                t_or(
                    "versions.bgutil_updated", "PO-token plugin updated (bgutil {version})"
                ).format(version=version),
                "ok",
            )

    def _compared(self, local: str, latest: str | None) -> None:
        self._ytdlp_latest = latest
        have, newest = version_tuple(local), version_tuple(latest)
        self._automatic(have is not None and newest is not None and newest > have)
        if self._installing:
            return
        if have is None or newest is None:
            self._yt_text, self._yt_tone, self._yt_clickable = (
                t("versions.yt_dlp_local", local=local),
                "",
                True,
            )
        elif newest > have:
            self._yt_text = t(
                "versions.yt_dlp_local_latest_click_to_update", local=local, latest=latest
            )
            self._yt_tone, self._yt_clickable = "warn", True
        else:
            self._yt_text, self._yt_tone = t("versions.yt_dlp_local_up_to_date", local=local), "ok"
            self._yt_clickable = False
        self.changed.emit()

    @Slot()
    def checkAll(self) -> None:
        """Help > Check for tool updates."""
        self.check_ffmpeg()
        path = find_binary("yt-dlp")
        if path:
            tasks.submit(
                partial(ytdlp_version, path),
                name="yt-dlp version",
                on_done=partial(self._found, path),
            )

    def _found(self, path: str, version: str) -> None:
        self.set_ytdlp(version, path, force=True)

    @Slot()
    def updateYtdlp(self) -> None:
        have, newest = version_tuple(self._ytdlp_local), version_tuple(self._ytdlp_latest)
        if have and newest and newest <= have:
            dialogs.showinfo(
                t("msg.ytdlp_update_title"),
                t("versions.yt_dlp_ytdlp_local_is_already_up", ytdlp_local=self._ytdlp_local),
            )
            return
        if self._ytdlp_path and not updater.is_app_managed(self._ytdlp_path):
            if not dialogs.askyesno(
                t("msg.ytdlp_update_title"),
                t("versions.this_yt_dlp_ytdlp_path_was_installed", ytdlp_path=self._ytdlp_path),
            ):
                return
        elif not dialogs.askyesno(t("msg.ytdlp_update_title"), t("msg.ytdlp_update_confirm")):
            return
        self._start_install()

    def _start_install(self) -> None:
        self._installing = True
        self._yt_text, self._yt_tone = t("app.status.ytdlp_updating"), "warn"
        self.changed.emit()
        self._set_status(t("app.status.ytdlp_updating"), "")
        tasks.submit(self._install, on_done=self._installed, name="yt-dlp update")

    def _install(self) -> tuple[str, str] | None:
        def log(msg: str) -> None:
            ui.call_soon(self._set_status, msg, "")

        if not updater.install_ytdlp(log):
            return None
        bgutil.update(log)  # the token plugin keeps up with yt-dlp (its failure isn't yt-dlp's)
        path = find_binary("yt-dlp")
        if not path:
            return None
        try:
            return ytdlp_version(path), path
        except proc.ProcessError:
            return "?", path

    def _installed(self, result: tuple[str, str] | None) -> None:
        self._installing = False
        if result is None:
            self._set_status(t("msg.ytdlp_update_failed"), "bad")
            self._yt_text, self._yt_tone = t("app.status.ytdlp_update_failed"), "bad"
            self.changed.emit()
            return
        self.set_ytdlp(*result)
        self._set_status(t("msg.ytdlp_update_complete"), "ok")
