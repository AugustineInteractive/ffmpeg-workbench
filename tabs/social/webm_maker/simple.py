"""WebM Maker: the Simple tab - a size profile, music mode, a trim, and what the
encode will come out as."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from core.i18n import t, t_or
from core.ops import webm
from core.scaling import px
from tabs.base_tab import CLR, MONO_FONT, UI_FONT
from tabs.kit.time_fields import RangePicker
from tabs.social.webm_maker.shared import Loaded

#: a line in the page's log
Say = Callable[[str], object]


class SimplePanel:
    """Pick a profile (size, sound, longest clip); the estimate follows."""

    def __init__(self, tab: tk.Misc, loaded: Loaded, source: Callable[[], str]) -> None:
        self._loaded = loaded
        prof = tk.LabelFrame(
            tab, text=t("webm_maker.profile_size_audio_max_duration"), padx=px(14), pady=px(8)
        )
        prof.pack(fill="x", padx=px(8), pady=px(8, 4))
        self.profile = tk.StringVar(value="6mb_audio")
        for key, label in webm.PROFILE_LABELS.items():
            tk.Radiobutton(
                prof, text=label, value=key, variable=self.profile, command=self.update_estimate
            ).pack(anchor="w")
        self.music = tk.BooleanVar(value=False)
        tk.Checkbutton(
            tab,
            text=t("webm_maker.prioritize_audio_quality_music_mode"),
            variable=self.music,
            command=self.update_estimate,
        ).pack(anchor="w", padx=px(14))
        tk.Label(
            tab,
            text=t("webm_maker.boosts_audio_bitrate_video_quality_drops"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
        ).pack(anchor="w", padx=px(14))
        box = tk.LabelFrame(tab, text=t("webm_maker.trim_optional"), padx=px(14), pady=px(6))
        box.pack(fill="x", padx=px(8), pady=px(4))
        row = tk.Frame(box)
        row.pack(fill="x")
        tk.Label(row, text=t("muter.from")).pack(side="left")
        self.trim = RangePicker(
            row,
            end_hint=t_or("hint.empty_to_the_end", "(empty = to the end)"),
            source=source,
            on_change=self.update_estimate,
        )
        self.trim.pack(side="left", padx=px(4))
        self._estimate = tk.Label(
            tab, text="", fg=CLR["accent"], font=(MONO_FONT, 10), justify="left"
        )
        self._estimate.pack(anchor="w", padx=px(14), pady=px(4, 8))

    def span(self) -> tuple[float, float]:
        """(start, length) of the trimmed part (ValueError when a time can't be read)."""
        start, until = self.trim.span()
        return start, webm.trimmed(start, until, self._loaded.duration)

    def update_estimate(self) -> None:
        label = getattr(self, "_estimate", None)
        if label is None:  # the trim answers while the page is still being made
            return
        src = self._loaded
        if not src.duration:
            label.config(text=t("webm_maker.estimated_load_a_source_file"))
            return
        try:
            _start, length = self.span()
        except ValueError:
            label.config(text=t("webm_maker.estimated_check_the_trim_times"))
            return
        st = webm.simple_settings(
            self.profile.get(), max(length, 0.1), src.width, src.height, src.fps, self.music.get()
        )
        if src.height > src.width:
            short = int(st.target_max_dim * src.width / src.height) // 2 * 2
            res = f"~{short}×{st.target_max_dim}"
        else:
            res = f"~{int(st.target_max_dim * src.height / src.width) // 2 * 2}p"
        audio = f" · {st.audio_bitrate_kbps} kbps audio" if st.audio_bitrate_kbps else ""
        label.config(
            text=t(
                "webm_maker.estimated_video_bitrate_kbps_kbps_video_audio",
                video_bitrate_kbps=st.video_bitrate_kbps,
                audio=audio,
                res=res,
                fps_cap=st.fps_cap,
            )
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
