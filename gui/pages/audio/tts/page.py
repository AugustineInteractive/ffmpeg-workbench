"""gui/pages/audio/tts/page.py - TTS Voice-Over

A voice-over from text: online neural voices (free, no key) or the computer's
own offline voice, with style presets, speed, pitch and volume.  Saved as its own
file, or put on a video (mixed, replacing its sound, or ducking it), with
subtitles alongside if wanted.  A preview plays in the page.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Callable
from functools import partial
from typing import ClassVar

from PySide6.QtCore import Slot

from core import ffmpeg as ff
from core import filekinds, tasks
from core import tts as tts_core
from core.i18n import t
from core.ops import voiceover as vo
from core.tools import ToolId
from gui.bridge import tidy
from gui.kit import common, dialogs
from gui.kit.note import Note
from gui.kit.page import FileBox, Page, SaveBox
from gui.pages.audio.tts.output import (
    Destination,
    Extras,
    OutputMode,
    VideoBox,
    default_speech_path,
)
from gui.pages.audio.tts.script import Player, ScriptBox
from gui.pages.audio.tts.voice import EngineBanner, VoicePicker, VoiceSliders


class TTSPage(Page):
    TOOL = ToolId.TTS_VOICE_OVER
    #: the names 1.4's recipes saved these settings under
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
        "out_row.var": "out_var",
        "video.path": "vid_var",
        "video_row.var": "vid_var",
        "video.timestamp.var": "timestamp.var",
        "video.mix_mode": "mix_mode_var",
        "video.orig_vol": "orig_vol_var",
        "video.fmt._text": "vid_fmt._text",
        "extras.srt": "srt_var",
        "extras.normalise": "normalise_var",
        "extras.pad_before": "pad_before_var",
        "extras.pad_after": "pad_after_var",
    }

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._vid_path = ""
        self._scratch_dir = ""
        self.engine = EngineBanner()
        self.sliders = VoiceSliders()
        self.script = ScriptBox(lambda: int(self.sliders.rate.get()))
        self.sliders.rate.trace_add("write", lambda *_: self.script.changed.emit())
        self.voice = VoicePicker(self.sliders)
        self.output = OutputMode()
        self.out_row = SaveBox(self.output.out, kind="media", ext=".mp3")
        self.video = VideoBox()
        self.video_row = FileBox(self.video.path, on_change=self._video_chosen)
        self.extras = Extras()
        self.where = Destination(self.output, self.video, self.extras)
        self.player = Player(self.log_line)
        self.status = Note()
        self.main_action = self._render

    def on_hide(self) -> None:
        super().on_hide()
        self.player.stop()

    def _video_chosen(self, p: str) -> None:
        self._vid_path = p
        if not self.output.out.get():
            self.output.out.set(os.path.splitext(p)[0] + "_voiceover.mp4")

    def load_file(self, path: str) -> bool:
        """A dropped file: a text or subtitle file becomes the script, a video the
        one to put the voice-over on."""
        kind = filekinds.kind_of(path)
        if kind in ("text", "subtitle"):
            self.script.read(path)
            return True
        if kind != "video":
            return False
        self.output.mode.set("video")
        self.video.path.set(path)
        self._video_chosen(path)
        return True

    # ── speaking ────────────────────────────────────────────────────────────
    def _voice(self) -> tts_core.Voice:
        return self.sliders.voice(self.engine.engine(), self.voice.voice_id())

    def _speak(self, text: str, out_path: str, on_ready: Callable[[str], object]) -> None:
        """Say *text* into *out_path* on a worker thread; *on_ready(path)* after."""
        if not self.engine.available():
            self._failed("No voice engine is available.")
            return

        def ready(srt: str | None) -> None:
            self.status.set(tidy(t("tts.tts_generated")), "ok")
            self.log_line(
                t("tts.tts_audio_ready_audio_path", audio_path=os.path.basename(out_path))
            )
            if srt:
                self.log_line(t("log.tts.srt_subtitle_data_captured"))
            on_ready(out_path)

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

    def _failed(self, msg: str) -> None:
        self.status.set(msg, "bad")
        self.log_line(t("tts.tts_error_msg", msg=msg))

    def _play(self, path: str) -> None:
        self.player.load(path)
        self.player.play()

    @Slot()
    def voiceSample(self) -> None:
        """Speak a short sample sentence in the chosen voice."""
        sample = (
            f"Hello, this is {self.voice.short_name()}. I can narrate your videos, create "
            "podcasts, or add voice-over to any project."
        )
        self.status.set(tidy(t("tts.generating_voice_sample")))
        self._speak(sample, self._scratch("voice_sample"), self._play)

    @Slot()
    def generatePreview(self) -> None:
        """Speak the whole script into the page's player (nothing is exported)."""
        text = self.script.text()
        if not text:
            dialogs.showwarning(t("common.warning"), t("tts.enter_some_text_first"))
            return
        self.status.set(tidy(t("tts.generating")))
        self.log_line(t("log.tts.generating_tts_preview"))

        def ready(path: str) -> None:
            self._play(path)
            self.log_line(t("log.tts.loaded_into_in_tab_player_press_play_to_replay"))

        self._speak(text, self._scratch("script_preview"), ready)

    # ── the export ──────────────────────────────────────────────────────────
    def _source(self) -> tuple[ff.MediaInfo | None, list[str], str] | None:
        """(video info or None, inputs, default output) - None after saying why not."""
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
            dialogs.showwarning(
                t("common.warning"), t("tts.padding_and_start_time_must_be_numbers")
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
        text = self.script.text()
        if not text:
            dialogs.showwarning(t("common.warning"), t("tts.enter_some_text_in_the_script_box"))
            return
        if not self.engine.available():
            dialogs.showwarning(t("common.warning"), t("tts.no_voice_engine_is_available"))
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
        self.status.set(tidy(t("tts.running_tts_engine")))
        common.queue_job(
            self,
            common.Job(
                name="TTS Voice-Over",
                out=out,
                work=partial(job.run, out=out),
                duration=info.duration if info else None,
                inputs=inputs,
            ),
        )
