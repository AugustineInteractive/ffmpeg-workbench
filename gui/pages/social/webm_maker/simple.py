"""WebM Maker: the Simple tab - a size profile, music mode, a trim, and what the
encode will come out as."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Property, QObject, Signal

from core.i18n import t, t_or
from core.ops import webm
from gui.kit.time_fields import Span
from gui.kit.var import BooleanVar, StringVar
from gui.pages.social.webm_maker.shared import Loaded

#: a line in the page's log
Say = Callable[[str], object]


class SimplePanel(QObject):
    """Pick a profile (size, sound, longest clip); the estimate follows."""

    page_part = True
    changed = Signal()

    def __init__(self, loaded: Loaded, source: Callable[[], str]) -> None:
        super().__init__()
        self._loaded = loaded
        self._estimate = ""
        self.profile = StringVar("6mb_audio")
        self.music = BooleanVar(False)
        self.trim = Span(
            end_hint=t_or("hint.empty_to_the_end", "(empty = to the end)"),
            source=source,
            on_change=self.update_estimate,
        )
        for var in (self.profile, self.music):
            var.trace_add("write", lambda *_: self.update_estimate())
        self.update_estimate()

    def span(self) -> tuple[float, float]:
        """(start, length) of the trimmed part (ValueError when a time can't be read)."""
        start, until = self.trim.span()
        return start, webm.trimmed(start, until, self._loaded.duration)

    def update_estimate(self) -> None:
        self._estimate = self._estimate_text()
        self.changed.emit()

    def _estimate_text(self) -> str:
        src = self._loaded
        if not src.duration:
            return t("webm_maker.estimated_load_a_source_file")
        try:
            _start, length = self.span()
        except ValueError:
            return t("webm_maker.estimated_check_the_trim_times")
        st = webm.simple_settings(
            self.profile.get(), max(length, 0.1), src.width, src.height, src.fps, self.music.get()
        )
        if src.height > src.width:
            short = int(st.target_max_dim * src.width / src.height) // 2 * 2
            res = f"~{short}×{st.target_max_dim}"
        else:
            res = f"~{int(st.target_max_dim * src.height / src.width) // 2 * 2}p"
        audio = f" · {st.audio_bitrate_kbps} kbps audio" if st.audio_bitrate_kbps else ""
        return t(
            "webm_maker.estimated_video_bitrate_kbps_kbps_video_audio",
            video_bitrate_kbps=st.video_bitrate_kbps,
            audio=audio,
            res=res,
            fps_cap=st.fps_cap,
        )

    def job(self, say: Say) -> webm.WebmJob:
        """The encode for the profile (ValueError, said to the person, when the clip
        can't be made in it)."""
        start, length = self.span()
        profile = self.profile.get()
        webm.check_simple(profile, start, length, self._loaded.duration)
        job, st, warn = webm.simple_job(
            profile, start, length, self._loaded.source(), self.music.get()
        )
        if st.video_bitrate_kbps == webm.VIDEO_BITRATE_FLOOR:
            say("⚠ Video bitrate floored at 50 kbps; quality will be very poor.")
        if warn:
            say(warn)
        say(
            f"Simple · {webm.PROFILE_LABELS[profile]} · ~{st.video_bitrate_kbps} kbps video · "
            f"{st.audio_bitrate_kbps} kbps audio · max {st.target_max_dim}px · {st.fps_cap:g} fps"
        )
        return job

    # QML ─────────────────────────────────────────────────────────────────────
    def _g_profiles(self) -> list[dict[str, str]]:
        return [{"value": k, "text": v} for k, v in webm.PROFILE_LABELS.items()]

    def _g_estimate(self) -> str:
        return self._estimate

    def _g_vars(self) -> dict[str, QObject]:
        return {"profile": self.profile, "music": self.music}

    def _g_trim(self) -> QObject:
        return self.trim

    profiles = Property("QVariantList", _g_profiles, constant=True)  # type: ignore[assignment]
    estimate = Property(str, _g_estimate, notify=changed)  # type: ignore[assignment]
    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    trimSpan = Property(QObject, _g_trim, constant=True)  # type: ignore[assignment]
