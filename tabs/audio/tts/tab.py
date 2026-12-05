"""TTS Voice-Over: the page - its boxes (script.py, voice.py, output.py, player.py)
in order, the speech made for the in-page player, and the export queued."""

from __future__ import annotations

import os
import tempfile
import tkinter as tk
from collections.abc import Callable
from functools import partial
from tkinter import messagebox
from typing import ClassVar

from core import ffmpeg as ff
from core import tasks
from core import tts as tts_core
from core.i18n import t
from core.ops import voiceover as vo
from core.scaling import px
from tabs.audio.tts.output import Extras, OutputMode, VideoBox, default_speech_path
from tabs.audio.tts.player import Player
from tabs.audio.tts.script import ScriptBox
from tabs.audio.tts.voice import EngineBanner, VoicePicker, VoiceSliders
from tabs.base_tab import CLR, UI_FONT, BaseTab, make_header
from tabs.kit import dialogs
from tabs.widgets import scroll_body


class TTSVoiceOverTab(BaseTab):
    #: the names Builder recipes saved these settings under before they moved into boxes
    RECIPE_KEYS: ClassVar[dict[str, str]] = {
        "engine.var": "_engine_var",
        "voice.name": "voice_var",
        "voice.preset": "preset_var",
        "sliders.rate": "rate_var",
        "sliders.pitch": "pitch_var",
        "sliders.vol": "vol_var",
        "output.mode": "mode_var",
        "output.fmt._text": "audio_fmt._text",
        "output.out": "out_var",
        "video.path": "vid_var",
        "video.timestamp.var": "timestamp.var",
        "video.mix_mode": "mix_mode_var",
        "video.orig_vol": "orig_vol_var",
        "video.fmt._text": "vid_fmt._text",
        "extras.srt": "srt_var",
        "extras.normalise": "normalise_var",
        "extras.pad_before": "pad_before_var",
        "extras.pad_after": "pad_after_var",
    }

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self._vid_path = ""  # the video the speech goes on
        self._scratch_dir = ""
        self._build_ui()

    def _say(self, msg: str) -> None:
        self.log(self.console, msg)

    def _build_ui(self) -> None:
        make_header(self, t("tab.tts_voice_over"), t("tts.subtitle"), icon="🗣")
        self.engine = EngineBanner(self)
        inner = scroll_body(self)
        self.script = ScriptBox(inner, self._rate)
        self.voice = VoicePicker(inner, lambda offsets: self.sliders.apply(offsets))
        self.sliders = VoiceSliders(inner)
        self.output = OutputMode(inner, self._mode_changed)
        self.video = VideoBox(inner, self._video_chosen)
        self.extras = Extras(inner)
        self._build_action_buttons(inner)
        self.player = Player(inner, self._say)
        self.console = self.make_console_block(inner, height=5, padx=px(16), pady=px(6))
        self.script.update_stats()

    def _rate(self) -> int:
        """The speed slider (0 until it's made: the script box comes first)."""
        sliders = getattr(self, "sliders", None)
        return sliders.rate.get() if sliders is not None else 0

    def _build_action_buttons(self, parent: tk.Misc) -> None:
        row = tk.Frame(parent)
        row.pack(pady=px(10, 4), padx=px(16), fill="x")
        for key, bg, width, command in (
            ("tts.generate_preview_button", "#1565C0", 20, self._generate_preview),
            ("tts.voice_sample", "#37474F", 16, self._preview_voice),
        ):
            tk.Button(
                row,
                text=t(key),
                bg=bg,
                fg="white",
                font=(UI_FONT, 11),
                width=width,
                command=command,
            ).pack(side="left", padx=px(6))
        self.btn_render = self.make_render_btn(
            row, t("tts.generate_export_button"), self._render, width=26
        )
        self.btn_render.pack(side="left", padx=px(6))
        self._status = tk.Label(row, text="", fg=CLR["accent"], font=(UI_FONT, 9))
        self._status.pack(side="left", padx=px(12))

    def _mode_changed(self) -> None:
        self.video.show(self.output.on_video(), after=self.output.box)

    def _video_chosen(self, p: str) -> None:
        self._vid_path = p
        if not self.output.out.get():
            self.output.out.set(os.path.splitext(p)[0] + "_voiceover.mp4")

    def load_file(self, path: str) -> bool:
        """A dropped file: a text or subtitle file becomes the script, a video
        the one to put the voice-over on."""
        if dialogs.kind_of(path) in ("text", "subtitle"):
            self.script.read(path)
            return True
        if dialogs.kind_of(path) != "video":
            return False
        self.output.mode.set("video")
        self._mode_changed()
        self.video.set(path)
        return True

    # ── Speaking ─────────────────────────────────────────────────────
    def _voice(self) -> tts_core.Voice:
        return self.sliders.voice(self.engine.engine(), self.voice.voice_id())

    def _speak(
        self, text: str, out_path: str, on_ready: Callable[[str, str | None], object]
    ) -> None:
        """Say *text* into *out_path* on a worker thread; *on_ready(path, srt)* after."""
        if not self.engine.available():
            self._failed("No voice engine is available.")
            return

        def ready(srt: str | None) -> None:
            self._spoken(out_path, srt)
            on_ready(out_path, srt)

        tasks.submit(
            partial(tts_core.synthesize, text, out_path, self._voice(), subtitles=False),
            on_done=ready,
            on_error=lambda e: self._failed(str(e)),
            name="TTS",
        )

    def _scratch(self, name: str) -> str:
        if not self._scratch_dir:
            self._scratch_dir = tempfile.mkdtemp(prefix="wme_tts_preview_")
        ext = ".mp3" if self.engine.engine() == "edge" else ".wav"
        return os.path.join(self._scratch_dir, name + ext)

    def _spoken(self, audio_path: str, srt_text: str | None) -> None:
        self._status.config(text=t("tts.tts_generated"), fg="#66BB6A")
        self._say(t("tts.tts_audio_ready_audio_path", audio_path=os.path.basename(audio_path)))
        if srt_text:
            self._say(t("log.tts.srt_subtitle_data_captured"))

    def _failed(self, msg: str) -> None:
        self._status.config(text=f"❌  {msg}", fg="#EF9A9A")
        self._say(t("tts.tts_error_msg", msg=msg))
        self.btn_render.config(state="normal", text=t("tts.generate_export"))

    def _play(self, path: str, _srt: str | None = None) -> None:
        self.player.load(path)
        self.player.play()

    def _preview_voice(self) -> None:
        """Speak a short sample sentence in the chosen voice."""
        sample = (
            f"Hello, this is {self.voice.short_name()}. I can narrate your videos, create "
            "podcasts, or add voice-over to any project."
        )
        self._status.config(text=t("tts.generating_voice_sample"), fg=CLR["accent"])
        self._speak(sample, self._scratch("voice_sample"), self._play)

    def _generate_preview(self) -> None:
        """Speak the whole script into the in-tab player (nothing is exported)."""
        text = self.script.text()
        if not text:
            messagebox.showwarning(t("common.warning"), t("tts.enter_some_text_first"), parent=self)
            return
        self._status.config(text=t("tts.generating"), fg=CLR["accent"])
        self._say(t("log.tts.generating_tts_preview"))

        def ready(path: str, _srt: str | None) -> None:
            self._play(path)
            self._say(t("log.tts.loaded_into_in_tab_player_press_play_to_replay"))

        self._speak(text, self._scratch("script_preview"), ready)

    # ── The export ───────────────────────────────────────────────────
    def _source(self) -> tuple[ff.MediaInfo | None, list[str], str] | None:
        """(video info or None, inputs, default output) - None after saying why it can't go on."""
        from tabs import common

        if not self.output.on_video():
            return None, [], default_speech_path(self.output.fmt.value)
        vid = (self.video.path.get() or self._vid_path).strip()
        info = common.check_source(self, vid)
        if info is None:
            return None
        self._vid_path = vid
        return info, [vid], self.suggest_output(vid, "voiceover")

    def _placement(self) -> vo.Placement | None:
        """Where the speech goes (None after saying the numbers are wrong)."""
        video = self.output.on_video()
        try:
            pads = self.extras.pads()
            offset = (
                (self.video.timestamp.seconds(0.0, t("tts.insert_at")) or 0.0) if video else 0.0
            )
        except ValueError:
            messagebox.showwarning(
                t("common.warning"), t("tts.padding_and_start_time_must_be_numbers"), parent=self
            )
            return None
        return vo.Placement(
            video=video,
            pads=pads,
            offset=offset,
            volume=1.0 + self.sliders.vol.get() / 100.0,
            normalise=self.extras.normalise.get(),
            fmt=self.output.fmt.value,
            replace=self.video.mix_mode.get() == "replace",
            duck=self.video.mix_mode.get() == "duck",
            original_volume=float(self.video.orig_vol.get()),
            video_out=self.video.fmt.value,
        )

    def _render(self) -> None:
        from tabs import common

        text = self.script.text()
        if not text:
            messagebox.showwarning(
                t("common.warning"), t("tts.enter_some_text_in_the_script_box"), parent=self
            )
            return
        if not self.engine.available():
            messagebox.showwarning(
                t("common.warning"), t("tts.no_voice_engine_is_available"), parent=self
            )
            return
        source = self._source()
        if source is None:
            return
        info, inputs, default = source
        placement = self._placement()
        if placement is None:
            return
        out = self.confirm_output(self.output.out.get().strip() or default, inputs)
        if not out:
            return
        self.output.out.set(out)
        job = vo.VoiceoverJob(
            text=text,
            voice=self._voice(),
            placement=placement,
            video=self._vid_path,
            info=info,
            subtitles=self.extras.srt.get(),
        )
        self._status.config(text=t("tts.running_tts_engine"), fg=CLR["accent"])
        common.queue_job(
            self,
            common.Job(
                name="TTS Voice-Over",
                out=out,
                work=partial(job.run, out=out),
                duration=info.duration if info else None,
                inputs=inputs,
            ),
            btn=self.btn_render,
            console=self.console,
        )
