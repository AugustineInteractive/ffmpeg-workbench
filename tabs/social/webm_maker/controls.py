"""WebM Maker: how the controls answer each other - the source's facts, size and
resolution fields, the bitrate budget and the estimates."""

from __future__ import annotations

import contextlib
import logging
import os
import tkinter as tk
from functools import partial

from core import ffmpeg as ff
from core import tasks
from core.i18n import t
from core.ops import webm
from core.scaling import px
from tabs.base_tab import CLR
from tabs.kit.tktyped import current_tab
from tabs.social.webm_maker.shared import (
    AUDIO_OPTIONS,
    PIX_FORMATS,
    QUALITY_PRESETS,
    PixFmt,
    snap_even,
)
from tabs.social.webm_maker.state import WebMState

logger = logging.getLogger("crossfader.social.webm_maker")


class ControlsPart(WebMState):
    """WebM Maker: how the controls answer each other - the source's facts, size and"""

    # ═════════════════════════════════════════════════════════════════════════
    #  Source
    # ═════════════════════════════════════════════════════════════════════════
    def _suggest_out(self) -> str:
        src = self.src_row.path
        return self.suggest_output(src, "web", ".webm") if src else ""

    def _source_changed(self, path: str) -> None:
        """Re-probe on every change (browse, typing, paste, drag-and-drop, recent files)."""
        tasks.submit(
            partial(ff.try_probe, path),
            on_done=lambda info: self._apply_probe(path, info),
            name="WebMProbe",
        )

    def _apply_probe(self, path: str, info: ff.MediaInfo | None) -> None:
        if path != self.src_row.path:
            return
        if info is None or not info.has_video:
            self._src_path, self._src_dur = "", 0.0
            self.src_info_lbl.config(text=t("webm_maker.not_a_readable_video"), fg=CLR["red"])
            self._update_simple_estimate()
            return
        v = info.require_video()
        w, h = v.display_size
        self._src_path = path
        self._src_w, self._src_h = w, h
        self._src_dur = info.duration
        self._src_fps = round(v.fps or 0.0, 3)
        self._src_pixfmt = v.pix_fmt or ""
        self._src_has_audio = info.has_audio
        self._aspect = w / h if h else 1.0
        mins, secs = divmod(int(info.duration), 60)
        size_mb = os.path.getsize(path) / 1024 / 1024 if os.path.isfile(path) else 0
        self.src_info_lbl.config(
            text=t(
                "webm_maker.w_h_src_fps_g_fps_mins",
                w=w,
                h=h,
                src_fps=self._src_fps,
                mins=mins,
                secs=secs,
                size_mb=size_mb,
            ),
            fg=CLR["accent"],
        )
        self._seed_resolution(w, h)
        self._refresh_pixfmt_dropdown()
        self._update_budget_label()
        self._update_simple_estimate()
        if not self.out_row.path:
            self.out_row.set(self._suggest_out())

    def _tab_changed(self) -> None:
        self.btn_render.config(text=t("webm_maker.encode_mode", mode=self._mode().title()))

    def _mode(self) -> str:
        try:
            return "simple" if current_tab(self.notebook) == 0 else "advanced"
        except tk.TclError:
            return "simple"

    # ═════════════════════════════════════════════════════════════════════════
    #  Simple estimate
    # ═════════════════════════════════════════════════════════════════════════
    def _simple_trim(self) -> tuple[float, float, float]:
        start, until = self.simple_trim.span()
        end = until or 0.0  # 0: to the end
        eff = (end if end > start else self._src_dur) - start
        return start, end, eff

    def _update_simple_estimate(self) -> None:
        if not hasattr(self, "simple_est_lbl"):
            return
        if not self._src_dur:
            self.simple_est_lbl.config(text=t("webm_maker.estimated_load_a_source_file"))
            return
        try:
            _s, _e, eff = self._simple_trim()
        except ValueError:
            self.simple_est_lbl.config(text=t("webm_maker.estimated_check_the_trim_times"))
            return
        st = webm.simple_settings(
            self.simple_profile_var.get(),
            max(eff, 0.1),
            self._src_w,
            self._src_h,
            self._src_fps,
            self.simple_music_var.get(),
        )
        portrait = self._src_h > self._src_w
        if portrait:
            short = int(st.target_max_dim * self._src_w / self._src_h) // 2 * 2
            res = f"~{short}×{st.target_max_dim}"
        else:
            res = f"~{int(st.target_max_dim * self._src_h / self._src_w) // 2 * 2}p"
        audio = f" · {st.audio_bitrate_kbps} kbps audio" if st.audio_bitrate_kbps else ""
        self.simple_est_lbl.config(
            text=t(
                "webm_maker.estimated_video_bitrate_kbps_kbps_video_audio",
                video_bitrate_kbps=st.video_bitrate_kbps,
                audio=audio,
                res=res,
                fps_cap=st.fps_cap,
            )
        )

    def _seed_resolution(self, w: int, h: int) -> None:
        self._lock_updating = True
        try:
            self.res_w_var.set(w)
            self.res_h_var.set(h)
            self.res_w_entry_var.set(str(w))
            self.res_h_entry_var.set(str(h))
            self.w_slider.config(to=max(7680, w))
            self.h_slider.config(to=max(4320, h))
        finally:
            self._lock_updating = False

    def _apply_res_preset(self, w: int, h: int) -> None:
        self._lock_updating = True
        try:
            self.res_w_var.set(w)
            self.res_h_var.set(h)
            self.res_w_entry_var.set(str(w))
            self.res_h_entry_var.set(str(h))
        finally:
            self._lock_updating = False

    def _refresh_pixfmt_dropdown(self) -> None:
        """Update the dropdown's first entry to show the detected source pix_fmt."""
        detected = (
            f"Source ({self._src_pixfmt})" if self._src_pixfmt else PIX_FORMATS[PixFmt.SOURCE]
        )
        self.pixfmt.relabel(PixFmt.SOURCE, detected)

    @staticmethod
    def _validate_int_or_empty(proposed: str) -> bool:
        """Tk validatecommand: accept empty or all-digit input only."""
        return proposed == "" or proposed.isdigit()

    def _on_w_slider(self, val: str) -> None:
        """Slider drag → commit width via the same path as entry-commit."""
        if self._lock_updating:
            return
        with contextlib.suppress(ValueError, TypeError):
            self._apply_w(int(float(val)))

    def _on_h_slider(self, val: str) -> None:
        if self._lock_updating:
            return
        with contextlib.suppress(ValueError, TypeError):
            self._apply_h(int(float(val)))

    def _commit_w_from_entry(self) -> None:
        """User pressed Enter or tabbed away — parse and apply, or revert."""
        raw = self.res_w_entry_var.get().strip()
        if not raw:
            # Empty: revert visible text to the slider's current value
            self.res_w_entry_var.set(str(self.res_w_var.get()))
            return
        try:
            w = int(raw)
        except ValueError:
            self.res_w_entry_var.set(str(self.res_w_var.get()))
            return
        if w < 2:
            # Below the minimum — revert so the entry doesn't show a stale value
            self.res_w_entry_var.set(str(self.res_w_var.get()))
            return
        self._apply_w(w)

    def _commit_h_from_entry(self) -> None:
        raw = self.res_h_entry_var.get().strip()
        if not raw:
            self.res_h_entry_var.set(str(self.res_h_var.get()))
            return
        try:
            h = int(raw)
        except ValueError:
            self.res_h_entry_var.set(str(self.res_h_var.get()))
            return
        if h < 2:
            self.res_h_entry_var.set(str(self.res_h_var.get()))
            return
        self._apply_h(h)

    def _apply_w(self, w: int) -> None:
        """Snap, set IntVar, and (if lock-aspect on) update height. Single source of truth."""
        if w < 2:
            return
        w = snap_even(w)
        self._lock_updating = True
        try:
            self.res_w_var.set(w)
            self.res_w_entry_var.set(str(w))
            if self.lock_ar_var.get() and self._aspect:
                h = snap_even(round(w / self._aspect))
                self.res_h_var.set(h)
                self.res_h_entry_var.set(str(h))
        finally:
            self._lock_updating = False

    def _apply_h(self, h: int) -> None:
        if h < 2:
            return
        h = snap_even(h)
        self._lock_updating = True
        try:
            self.res_h_var.set(h)
            self.res_h_entry_var.set(str(h))
            if self.lock_ar_var.get() and self._aspect:
                w = snap_even(round(h * self._aspect))
                self.res_w_var.set(w)
                self.res_w_entry_var.set(str(w))
        finally:
            self._lock_updating = False

    def _mirror_w_to_entry(self, *_: str) -> None:
        """IntVar changed (from slider or programmatic seed) → mirror to entry,
        unless _apply_* already did it or the entry currently has focus."""
        if self._lock_updating:
            return
        try:
            if self.focus_get() is self.w_entry:
                return
        except (KeyError, tk.TclError):
            # focus_get() can raise during widget teardown
            return
        self.res_w_entry_var.set(str(self.res_w_var.get()))

    def _mirror_h_to_entry(self, *_: str) -> None:
        if self._lock_updating:
            return
        try:
            if self.focus_get() is self.h_entry:
                return
        except (KeyError, tk.TclError):
            return
        self.res_h_entry_var.set(str(self.res_h_var.get()))

    # ═════════════════════════════════════════════════════════════════════════
    #  Budget label
    # ═════════════════════════════════════════════════════════════════════════
    def _update_budget_label(self) -> None:
        try:
            size_mb = float(self.size_limit_var.get())
            dur = self._src_dur

            # Subtract audio from budget
            audio_key = (
                self.audio_codec_var.get() if hasattr(self, "audio_codec_var") else "No audio track"
            )
            audio_kbps = 0
            if AUDIO_OPTIONS.get(audio_key):
                try:
                    audio_kbps = int(self.audio_br_var.get().replace("k", ""))
                except ValueError:
                    logger.debug("_update_budget_label: best-effort step failed", exc_info=True)
                    audio_kbps = 128

            if dur > 0:
                total_bits = size_mb * 1024 * 1024 * 8
                audio_bits = audio_kbps * 1000 * dur
                video_bits = max(0, total_bits - audio_bits)
                video_kbps = video_bits / dur / 1000
                self.budget_lbl.config(
                    text=(
                        t(
                            "webm_maker.video_kbps_0f_kbps_video_bitrate_size",
                            video_kbps=video_kbps,
                            size_mb=size_mb,
                            dur=dur,
                        )
                    ),
                    fg=CLR["accent"] if video_kbps > 100 else CLR["red"],
                )
            else:
                self.budget_lbl.config(
                    text=t("webm_maker.load_a_source_file_to_see_bitrate_estimate"), fg=CLR["fgdim"]
                )
        except (ValueError, AttributeError):
            pass

    # ═════════════════════════════════════════════════════════════════════════
    #  Codec / audio change handlers
    # ═════════════════════════════════════════════════════════════════════════
    def _on_codec_change(self) -> None:
        is_vp9 = self.codec_var.get() == "VP9"
        for w in self.vp9_extra_widgets:
            if is_vp9:
                w.pack(fill="x", pady=px(2))
            else:
                w.pack_forget()

    def _on_use_source_res_toggle(self) -> None:
        """Enable/disable all child controls in the Resolution section."""
        locked = self.use_source_res_var.get()
        state = "disabled" if locked else "normal"
        # Standard widgets accept "normal" / "disabled"
        for w in (
            self.lock_ar_cb,
            self.w_slider,
            self.w_entry,
            self.h_slider,
            self.h_entry,
            self._res_preset_label,
            *self._res_preset_btns,
        ):
            w.config(state=state)
        if not locked:
            # Returning to manual mode — make sure aspect lock is on by default
            self.lock_ar_var.set(True)

    def _on_audio_change(self, *_: object) -> None:
        has_audio = AUDIO_OPTIONS.get(self.audio_codec_var.get()) is not None
        self.audio_br_cb.config(state="readonly" if has_audio else "disabled")
        self._update_budget_label()

    def _on_size_limit_toggle(self) -> None:
        """Show size controls OR CRF controls — never both."""
        if self.size_limit_enabled_var.get():
            self.crf_controls.pack_forget()
            self.size_controls.pack(fill="x")
        else:
            self.size_controls.pack_forget()
            # Seed CRF from current preset before revealing
            self._seed_crf_from_preset()
            self.crf_controls.pack(fill="x")
        self._update_budget_label()

    def _on_quality_change(self) -> None:
        """When user changes quality preset, reseed CRF if it's user-visible."""
        if not self.size_limit_enabled_var.get():
            self._seed_crf_from_preset()

    def _seed_crf_from_preset(self) -> None:
        preset = next(p for p in QUALITY_PRESETS if p.label == self.quality_var.get())
        self.crf_var.set(preset.crf)
