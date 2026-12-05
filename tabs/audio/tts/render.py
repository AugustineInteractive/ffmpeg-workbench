"""TTS Voice-Over: putting the voice on a video - where it goes and the final render."""

from __future__ import annotations

import os
from functools import partial
from tkinter import messagebox

from core import ffmpeg as ff
from core.i18n import t
from core.ops import voiceover as vo
from core.scaling import px
from tabs.audio.tts.speech import SpeechPart
from tabs.base_tab import CLR
from tabs.kit import dialogs


class RenderPart(SpeechPart):
    """TTS Voice-Over: putting the voice on a video - where it goes and the final render."""

    def _on_mode_change(self) -> None:
        if self.mode_var.get() == "video":
            self._video_lf.pack(
                fill="x",
                padx=px(16),
                pady=px(4),
                after=self._video_lf.master.children.get(
                    list(self._video_lf.master.children)[-2], self._video_lf
                ),
            )
        else:
            self._video_lf.pack_forget()

    def _browse_video(self) -> None:
        p = dialogs.askopenfilename(
            filetypes=[("Video", "*.mp4 *.mov *.mkv *.avi *.webm"), ("All", t("ducker.item_2"))]
        )
        self._set_video(p)

    def _set_video(self, p: str) -> None:
        if p:
            self._vid_path = p
            self.vid_var.set(p)
            base = os.path.splitext(p)[0]
            if not self.out_var.get():
                self.out_var.set(base + "_voiceover.mp4")

    # ─────────────────────────────────────────────────────────────────────
    #  Main render
    # ─────────────────────────────────────────────────────────────────────
    def _voiceover_source(self) -> tuple[ff.MediaInfo | None, list[str], str] | None:
        """(video info or None, inputs, default output) - None after saying why it can't go on."""
        from tabs import common

        if self.mode_var.get() != "video":
            ext = vo.SPEECH_EXT[self.audio_fmt.value]
            return None, [], os.path.join(os.path.expanduser("~"), "voiceover" + ext)
        vid = (self.vid_var.get() or getattr(self, "_vid_path", "")).strip()
        info = common.check_source(self, vid)
        if info is None:
            return None
        self._vid_path = vid
        return info, [vid], self.suggest_output(vid, "voiceover")

    def _placement(self) -> vo.Placement | None:
        """Where the speech goes (None after saying the numbers are wrong)."""
        video = self.mode_var.get() == "video"
        try:
            pads = (
                max(0.0, float(self.pad_before_var.get() or 0)),
                max(0.0, float(self.pad_after_var.get() or 0)),
            )
            offset = (self.timestamp.seconds(0.0, t("tts.insert_at")) or 0.0) if video else 0.0
        except ValueError:
            messagebox.showwarning(
                t("common.warning"),
                t("tts.padding_and_start_time_must_be_numbers"),
                parent=self,
            )
            return None
        return vo.Placement(
            video=video,
            pads=pads,
            offset=offset,
            volume=1.0 + self.vol_var.get() / 100.0,
            normalise=self.normalise_var.get(),
            fmt=self.audio_fmt.value,
            replace=self.mix_mode_var.get() == "replace",
            original_volume=float(self.orig_vol_var.get()),
            video_out=self.vid_fmt.value,
        )

    def _render(self) -> None:
        from tabs import common

        text = self._get_text()
        if not text:
            messagebox.showwarning(
                t("common.warning"), t("tts.enter_some_text_in_the_script_box"), parent=self
            )
            return
        if not self._engine_var.get():
            messagebox.showwarning(
                t("common.warning"), t("tts.no_voice_engine_is_available"), parent=self
            )
            return
        source = self._voiceover_source()
        if source is None:
            return
        info, inputs, default = source
        placement = self._placement()
        if placement is None:
            return
        out = self.confirm_output(self.out_var.get().strip() or default, inputs)
        if not out:
            return
        self.out_var.set(out)
        job = vo.VoiceoverJob(
            text=text,
            voice=self._synth_settings(),
            placement=placement,
            video=self._vid_path,
            info=info,
            subtitles=self.srt_var.get(),
        )

        self._gen_status.config(text=t("tts.running_tts_engine"), fg=CLR["accent"])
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
