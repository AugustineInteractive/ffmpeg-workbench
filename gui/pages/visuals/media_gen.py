"""gui/pages/visuals/media_gen.py - Media Generator

Synthetic media for testing, calibration and B-roll: SMPTE/EBU colour bars,
moving test patterns, a classic countdown leader with "2-pop", solid
colours, TV static, gradients and generative patterns - with line-up tones,
noise or silence, at any common resolution and frame rate.
"""

from __future__ import annotations

import contextlib
import os

from PySide6.QtCore import Property, Signal, Slot

from core.i18n import Choices, Labels, t
from core.ops.media_gen import AUDIO_EXTS, Generate, generate_cmd
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.page import Page, SaveBox
from gui.kit.var import BooleanVar, StringVar
from gui.kit.widgets import ColourBox

PATTERNS = Labels(
    "media_gen.patterns",
    {
        "smpte_hd": "SMPTE HD colour bars",
        "smpte": "SMPTE colour bars",
        "ebu": "EBU colour bars (75%)",
        "testsrc": "Moving test pattern",
        "countdown": "Countdown leader (with 2-pop)",
        "sync": "Sync test (a flash and a beep every second)",
        "color": "Solid colour",
        "black": "Black",
        "static": "TV static",
        "gradient": "Animated gradient",
        "mandelbrot": "Mandelbrot zoom",
        "life": "Game of Life",
        "none": "No video (audio file only)",
    },
)
AUDIO = Labels(
    "media_gen.audio",
    {
        "tone18": "1 kHz tone at −18 dBFS (EBU line-up)",
        "tone20": "1 kHz tone at −20 dBFS (SMPTE line-up)",
        "tone": "Sine tone at a chosen frequency",
        "pop": "2-pop beep (for countdown leaders)",
        "beeps": "A beep every second (for sync tests)",
        "pink": "Pink noise",
        "white": "White noise",
        "silence": "Silence",
        "none": "No audio",
    },
)
SIZES = Choices(
    "media_gen.sizes",
    {
        "3840×2160 (4K UHD)": (3840, 2160),
        "2560×1440 (QHD)": (2560, 1440),
        "1920×1080 (Full HD)": (1920, 1080),
        "1280×720 (HD)": (1280, 720),
        "1080×1920 (vertical 9:16)": (1080, 1920),
        "1080×1080 (square)": (1080, 1080),
        "720×576 (PAL SD)": (720, 576),
        "720×480 (NTSC SD)": (720, 480),
    },
)
RATES = {
    "23.976": "24000/1001",
    "24": "24",
    "25": "25",
    "29.97": "30000/1001",
    "30": "30",
    "50": "50",
    "59.94": "60000/1001",
    "60": "60",
}


class MediaGeneratorPage(Page):
    TOOL = ToolId.MEDIA_GENERATOR
    shownChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._hint = ""
        self.pattern_var = StringVar(PATTERNS["smpte_hd"])
        self.colour_btn = ColourBox("#202020")
        self.size_var = StringVar(SIZES.label("1920×1080 (Full HD)"))
        self.rate_var = StringVar("25")
        self.dur_var = StringVar("10")
        self.audio_var = StringVar(AUDIO["tone18"])
        self.freq_var = StringVar("440")
        self.timecode_var = BooleanVar(False)
        self.out_row = SaveBox(kind="media", suggest=self._suggest_name)
        for var in (self.pattern_var, self.audio_var):
            var.trace_add("write", lambda *_: self.shownChanged.emit())
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_patterns(self) -> list[str]:
        return list(PATTERNS.values())

    def _g_audios(self) -> list[str]:
        return list(AUDIO.values())

    def _g_sizes(self) -> list[str]:
        return list(SIZES)

    def _g_rates(self) -> list[str]:
        return list(RATES)

    def _g_hint(self) -> str:
        return self._hint

    def _g_code(self) -> str:
        return self.pattern()

    def _g_audio_code(self) -> str:
        return self.audio()

    patternChoices = Property("QVariantList", _g_patterns, constant=True)  # type: ignore[assignment]
    audioChoices = Property("QVariantList", _g_audios, constant=True)  # type: ignore[assignment]
    sizeChoices = Property("QVariantList", _g_sizes, constant=True)  # type: ignore[assignment]
    rateChoices = Property("QVariantList", _g_rates, constant=True)  # type: ignore[assignment]
    hint = Property(str, _g_hint, notify=shownChanged)  # type: ignore[assignment]
    patternCode = Property(str, _g_code, notify=shownChanged)  # type: ignore[assignment]
    audioCode = Property(str, _g_audio_code, notify=shownChanged)  # type: ignore[assignment]

    @Slot()
    def patternChosen(self) -> None:
        """A pattern picked by hand: the sound that goes with it, and what it does."""
        self._pattern_changed()

    # ── helpers ─────────────────────────────────────────────────────────────
    def pattern(self) -> str:
        return next((k for k, v in PATTERNS.items() if v == self.pattern_var.get()), "smpte_hd")

    def audio(self) -> str:
        return next((k for k, v in AUDIO.items() if v == self.audio_var.get()), "none")

    def _suggest_name(self) -> str:
        from core.paths import user_videos_dir

        ext = ".wav" if self.pattern() == "none" else ".mp4"
        return os.path.join(user_videos_dir(), f"{self.pattern()}{ext}")

    def _pattern_changed(self) -> None:
        p = self.pattern()
        if p == "countdown":
            self.audio_var.set(AUDIO["pop"])
            self._hint = t("mgen.counts_down_from_the_duration_at_least")
        elif p == "sync":
            self.audio_var.set(AUDIO["beeps"])
            self._hint = t("mgen.sync_hint")
        elif p == "none":
            self._hint = t("mgen.only_the_audio_is_written_choose_a")
        else:
            self._hint = ""
        self.shownChanged.emit()

    # ── render ──────────────────────────────────────────────────────────────
    def _numbers(self, audio: str) -> tuple[float, float] | None:
        try:
            dur = common.number(self.dur_var.get(), t("splicer.column_duration"), 0.1, 3600)
            freq = (
                common.number(self.freq_var.get(), t("mgen.frequency"), 10, 22000)
                if audio == "tone"
                else 1000
            )
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return None
        return dur, freq

    def _output(self, pattern: str) -> str | None:
        out = self.out_row.path or self._suggest_name()
        if pattern == "none" and os.path.splitext(out)[1].lower() not in AUDIO_EXTS:
            out = os.path.splitext(out)[0] + ".wav"
        out = self.confirm_output(out, [], default_ext=".wav" if pattern == "none" else ".mp4")
        if out:
            self.out_row.set(out)
        return out

    def _render(self) -> None:
        pattern, audio = self.pattern(), self.audio()
        numbers = self._numbers(audio)
        if numbers is None:
            return
        if pattern == "none" and audio == "none":
            dialogs.showwarning(t("common.warning"), t("mgen.choose_a_pattern_or_an_audio_signal"))
            return
        out = self._output(pattern)
        if not out:
            return
        w, h = SIZES.get(self.size_var.get(), (1920, 1080))
        spec = Generate(
            pattern=pattern,
            audio=audio,
            seconds=numbers[0],
            width=w,
            height=h,
            rate=RATES.get(self.rate_var.get(), "25"),
            colour=self.colour_btn.rgb,
            freq=numbers[1],
            timecode=self.timecode_var.get(),
        )
        cmd, dur, textfile = generate_cmd(spec, out)
        self.log_line(
            t(
                "mgen.generating_pattern_var_w_h_rate_var",
                pattern_var=self.pattern_var.get(),
                w=w,
                h=h,
                rate_var=self.rate_var.get(),
                dur=dur,
            )
        )

        def done(rc: int) -> None:
            if textfile:
                with contextlib.suppress(OSError):
                    os.remove(textfile)
            self.show_result(rc, out)

        self.run_ffmpeg(cmd, on_done=done, duration=dur, output=out, name="Media Generator")
