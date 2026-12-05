"""TTS Voice-Over: the voice - engines, presets, making the speech and playing it
back in the page."""

from __future__ import annotations

import contextlib
import os
import tempfile
import time
import tkinter as tk
from collections.abc import Callable
from functools import partial
from tkinter import messagebox

from core import ffmpeg as ff
from core import proc as _proc
from core import tasks
from core import tts as tts_core
from core.i18n import t
from core.ops import voiceover as vo
from tabs.audio.tts.shared import STYLE_PRESETS, VOICE_DESCS, VOICE_IDS, engine_edge
from tabs.audio.tts.text import TextPart
from tabs.base_tab import CLR


class SpeechPart(TextPart):
    """TTS Voice-Over: the voice - engines, presets, making the speech and playing it"""

    def _out_ext(self) -> str:
        """A video, or the speech alone in the chosen format."""
        return ".mp4" if self.mode_var.get() == "video" else vo.SPEECH_EXT[self.audio_fmt.value]

    def _engine(self) -> str:
        return "edge" if self._engine_var.get() == engine_edge() else "system"

    def _engine_changed(self) -> None:
        if not hasattr(self, "_engine_note"):
            return
        if self._engine() == "edge":
            self._engine_note.config(text=t("tts.needs_internet_uses_the_proxy_from_settings"))
        else:
            self._engine_note.config(text=t("tts.works_offline_the_voice_list_and_pitch"))

    def _on_voice_change(self, *_: object) -> None:
        name = self.voice_var.get()
        self._voice_desc_lbl.config(text=VOICE_DESCS.get(name, ""))

    def _apply_preset(self, *_: object) -> None:
        p = STYLE_PRESETS.get(self.preset_var.get(), {})
        if p:

            def parse_int(s: str) -> int:
                return int(s.replace("%", "").replace("Hz", "").replace("+", ""))

            if hasattr(self, "rate_var"):
                self.rate_var.set(parse_int(p["rate"]))
                self.pitch_var.set(parse_int(p["pitch"]))
                self.vol_var.set(parse_int(p["volume"]))

    # ─────────────────────────────────────────────────────────────────────
    #  TTS generation
    # ─────────────────────────────────────────────────────────────────────
    def _edge_voice_str(self) -> tuple[str, str, str, str]:
        name = self.voice_var.get()
        vid = VOICE_IDS.get(name, "en-US-BrianMultilingualNeural")
        rate = self.rate_var.get()
        pitch = self.pitch_var.get()
        vol = self.vol_var.get()
        rate_s = f"+{rate}%" if rate >= 0 else f"{rate}%"
        pitch_s = f"+{pitch}Hz" if pitch >= 0 else f"{pitch}Hz"
        vol_s = f"+{vol}%" if vol >= 0 else f"{vol}%"
        return vid, rate_s, pitch_s, vol_s

    def _synth_settings(self) -> tts_core.Voice:
        voice_id, rate, pitch, volume = self._edge_voice_str()
        return tts_core.Voice(self._engine(), voice_id, rate, pitch, volume)

    def _synth_async(
        self,
        text: str,
        out_path: str,
        with_subs: bool,
        on_ready: Callable[[str, str | None], object],
    ) -> None:
        """Speak *text* in a worker thread, then call on_ready(path, srt) on the UI thread."""
        if not self._engine_var.get():
            self._on_tts_error("No voice engine is available.")
            return
        cfg = self._synth_settings()

        def ready(srt: str | None) -> None:
            self._on_tts_done(out_path, srt)
            on_ready(out_path, srt)

        tasks.submit(
            partial(tts_core.synthesize, text, out_path, cfg, subtitles=with_subs),
            on_done=ready,
            on_error=lambda e: self._on_tts_error(str(e)),
            name="TTS",
        )

    def _scratch(self, name: str) -> str:
        if not getattr(self, "_scratch_dir", None):
            self._scratch_dir = tempfile.mkdtemp(prefix="wme_tts_preview_")
        ext = ".mp3" if self._engine() == "edge" else ".wav"
        return os.path.join(self._scratch_dir, name + ext)

    def _on_tts_done(self, audio_path: str, srt_text: str | None) -> None:
        self._tts_audio_path = audio_path
        self._pending_srt = srt_text
        self._gen_status.config(text=t("tts.tts_generated"), fg="#66BB6A")
        self.log(
            self.console,
            t("tts.tts_audio_ready_audio_path", audio_path=os.path.basename(audio_path)),
        )
        if srt_text:
            self.log(self.console, t("log.tts.srt_subtitle_data_captured"))

    def _on_tts_error(self, msg: str) -> None:
        self._gen_status.config(text=f"❌  {msg}", fg="#EF9A9A")
        self.log(self.console, t("tts.tts_error_msg", msg=msg))
        self.btn_render.config(state="normal", text=t("tts.generate_export"))

    # ─────────────────────────────────────────────────────────────────────
    #  In-tab player (ffplay -nodisp)
    # ─────────────────────────────────────────────────────────────────────
    def _player_load(self, path: str) -> None:
        """Load a generated audio file into the in-tab player."""
        self._player_stop()
        self._player_path = path
        name = os.path.basename(path)
        self._player_file_lbl.config(text=name)
        self._btn_play.config(state="normal")
        self._btn_stop.config(state="disabled")
        self._player_time_lbl.config(text="00:00")

    def _player_play(self) -> None:
        """Play _player_path via ffplay -nodisp (no window, audio only)."""
        if not self._player_path or not os.path.exists(self._player_path):
            return
        self._player_stop()
        cmd = ff.listen_cmd(self._player_path)
        try:
            self._player_proc = _proc.spawn(cmd)
        except _proc.ProcessError as e:
            self.log(self.console, t("tts.warn_ffplay_failed_e", e=e))
            return
        self._player_start_time = time.monotonic()
        self._btn_play.config(state="disabled")
        self._btn_stop.config(state="normal")
        self._player_tick()

    def _player_stop(self) -> None:
        """Stop playback and reset the timer."""
        if self._player_proc:
            _proc.kill_tree(self._player_proc)
            self._player_proc = None
        if self._player_timer:
            with contextlib.suppress(tk.TclError):
                self.after_cancel(self._player_timer)
            self._player_timer = None
        self._player_time_lbl.config(text="00:00")
        if self._player_path:
            self._btn_play.config(state="normal")
        self._btn_stop.config(state="disabled")

    def _player_tick(self) -> None:
        """Update the elapsed-time counter every second."""
        if self._player_proc and self._player_proc.poll() is None:
            elapsed = int(time.monotonic() - self._player_start_time)
            m, s = divmod(elapsed, 60)
            self._player_time_lbl.config(text=f"{m:02d}:{s:02d}")
            self._player_timer = self.after(1000, self._player_tick)
        else:
            # Playback finished naturally
            self._player_stop()

    # ─────────────────────────────────────────────────────────────────────
    #  Preview (generate + load into player, no export)
    # ─────────────────────────────────────────────────────────────────────
    def _play_sample(self, path: str, _srt: str | None) -> None:
        self._player_load(path)
        self._player_play()

    def _preview_voice(self) -> None:
        """Speak a short sample sentence in the chosen voice."""
        name = self.voice_var.get().split("(")[0].strip()
        sample = (
            f"Hello, this is {name}. I can narrate your videos, create podcasts, "
            "or add voice-over to any project."
        )
        self._gen_status.config(text=t("tts.generating_voice_sample"), fg=CLR["accent"])
        self._synth_async(
            sample,
            self._scratch("voice_sample"),
            False,
            self._play_sample,
        )

    def _generate_preview(self) -> None:
        """Speak the whole script into the in-tab player (nothing is exported)."""
        text = self._get_text()
        if not text:
            messagebox.showwarning(t("common.warning"), t("tts.enter_some_text_first"), parent=self)
            return
        self._gen_status.config(text=t("tts.generating"), fg=CLR["accent"])
        self.log(self.console, t("log.tts.generating_tts_preview"))

        def ready(path: str, _srt: str | None) -> None:
            self._player_load(path)
            self._player_play()
            self.log(self.console, t("log.tts.loaded_into_in_tab_player_press_play_to_replay"))

        self._synth_async(text, self._scratch("script_preview"), False, ready)
