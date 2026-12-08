"""gui/pages/audio/dynamics.py - Audio Dynamics

A professional sound chain (as DaVinci Resolve Fairlight's dynamics and EQ),
applied in order, each stage switched on or off on its own:

  0. Rumble & hiss - high-pass and low-pass filters; off by default
  1. Noise gate    - cuts sound below a threshold (kills room noise)
  2. EQ            - 5-band parametric equaliser
  3. Compressor    - controls dynamic range
  4. De-esser      - reduces harsh sibilance (S/SH sounds)
  5. Stereo width  - narrower (towards mono) or wider stereo; off by default
  6. Limiter       - hard ceiling to prevent clipping

"Preview" plays a few seconds with the chain applied.
"""

from __future__ import annotations

from typing import Any, ClassVar, NamedTuple

from PySide6.QtCore import Property, Slot

from core import ffmpeg as ff
from core.i18n import t, t_or
from core.ops import dynamics as dyn
from core.ops.dynamics import VoicePreset
from core.ops.shared import audio_filter_cmd
from core.tools import ToolId
from gui.bridge import tidy
from gui.kit import common, listen
from gui.kit.note import Note
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import BooleanVar, DoubleVar, StringVar


class EqBand(NamedTuple):
    """One row of EQ_BANDS: name, FFmpeg filter, frequency (Hz), tip."""

    name: str
    kind: str
    freq: int
    tip: str


EQ_BANDS = [
    EqBand("Low-shelf", "lowshelf", 80, t("dynamics.low_end_boost_for_warmth_cut_for_thinness")),
    EqBand("Low-mid", "peaking", 300, t("dynamics.mud_zone_cut_to_clean_up_muddy_speech")),
    EqBand("Presence", "peaking", 2500, t("dynamics.voice_presence_boost_for_clarity")),
    EqBand("High-mid", "peaking", 5000, t("dynamics.air_brightness_boost_for_sparkle")),
    EqBand("High-shelf", "highshelf", 10000, t("dynamics.top_end_air")),
]

VOICE_PRESETS: dict[str, VoicePreset | None] = {
    t("dynamics.flat_bypass_all"): None,
    t("dynamics.podcast_voice_warm_clear"): VoicePreset(
        gate_thresh=-40,
        gate_ratio=4,
        comp_thresh=-18,
        comp_ratio=3,
        comp_attack=5,
        comp_release=80,
        eq=((80, -2), (300, -3), (2500, 3), (5000, 1), (10000, 0)),
        limit_thresh=-1,
    ),
    t_or("dynamics.preset.youtube_voiceover_punchy", "YouTube voiceover: punchy"): VoicePreset(
        gate_thresh=-45,
        gate_ratio=6,
        comp_thresh=-15,
        comp_ratio=4,
        comp_attack=3,
        comp_release=60,
        eq=((80, 2), (300, -4), (2500, 4), (5000, 2), (10000, 1)),
        limit_thresh=-0.5,
    ),
    t_or("dynamics.preset.music_mastering_balanced", "Music mastering: balanced"): VoicePreset(
        gate_thresh=-60,
        gate_ratio=2,
        comp_thresh=-12,
        comp_ratio=2,
        comp_attack=20,
        comp_release=200,
        eq=((80, 0), (300, -1), (2500, 0), (5000, 1), (10000, 2)),
        limit_thresh=-0.1,
    ),
    t_or("dynamics.preset.de_harsh_reduce_harshness", "De-harsh: reduce harshness"): VoicePreset(
        gate_thresh=-50,
        gate_ratio=2,
        comp_thresh=-20,
        comp_ratio=3,
        comp_attack=10,
        comp_release=100,
        eq=((80, 0), (300, -2), (2500, -3), (5000, -2), (10000, 0)),
        limit_thresh=-1,
    ),
}


class Knob(NamedTuple):
    """One slider: the control's name, its label, range, step, default and unit."""

    name: str
    label: str
    lo: float
    hi: float
    default: float
    res: float
    unit: str = ""


def _stages() -> list[tuple[str, str, str, str, bool, list[Knob]]]:
    """(switch, title, icon, hint, on at first, knobs) for each stage, in order."""
    attack, release = t("ducker.lbl_attack_ms"), t("ducker.lbl_release_ms")
    threshold = t("dynamics.threshold_db")
    return [
        ("cleanup_on", t("dynamics.0_rumble_hiss"), "funnel", t("dynamics.cleanup_hint"), False, [
            Knob("highpass", t("dynamics.high_pass_hz"), 20, 300, 80, 5, " Hz"),
            Knob("lowpass", t("dynamics.low_pass_hz"), 3000, dyn.LOWPASS_OFF, dyn.LOWPASS_OFF, 500, " Hz"),
        ]),
        ("gate_on", t("dynamics.1_noise_gate"), "door-open",
         t("dynamics.cuts_everything_below_the_threshold_silences_roo"), True, [
            Knob("gate_thresh", threshold, -80, 0, -40, 0.5, " dB"),
            Knob("gate_ratio", t("dynamics.ratio"), 1, 10, 4, 0.5, ":1"),
            Knob("gate_attack", attack, 1, 200, 5, 1, " ms"),
            Knob("gate_release", release, 10, 2000, 80, 10, " ms"),
        ]),
        ("eq_on", t("dynamics.2_parametric_eq_5_bands"), "sliders-vertical", "", True, [
            Knob(f"eq{i}", t("dynamics.name_freq_hz", name=b.name, freq=b.freq), -12, 12, 0, 0.5, " dB")
            for i, b in enumerate(EQ_BANDS)
        ]),
        ("comp_on", t("dynamics.3_compressor"), "shrink",
         t("dynamics.raises_quiet_parts_and_lowers_loud_peaks_makes_s"), True, [
            Knob("comp_thresh", threshold, -60, 0, -18, 0.5, " dB"),
            Knob("comp_ratio", t("dynamics.ratio"), 1, 20, 3, 0.5, ":1"),
            Knob("comp_attack", attack, 0.1, 200, 5, 0.1, " ms"),
            Knob("comp_release", release, 10, 2000, 80, 10, " ms"),
            Knob("comp_makeup", t("dynamics.makeup_gain_db"), 0, 24, 0, 0.5, " dB"),
        ]),
        ("deess_on", t("dynamics.4_de_esser"), "wind",
         t("dynamics.targets_harsh_s_sh_sibilance_at_the_chosen_frequ"), True, [
            Knob("deess_freq", t("dynamics.frequency_hz"), 2000, 16000, 6000, 100, " Hz"),
            Knob("deess_thresh", t("dynamics.threshold"), 0, 1, 0.1, 0.01),
        ]),
        ("width_on", t("dynamics.5_stereo_width"), "move-horizontal", t("dynamics.width_hint"), False, [
            Knob("width", t("dynamics.width"), 0, 2.5, 1.0, 0.05, "×"),
        ]),
        ("limit_on", t("dynamics.6_limiter"), "brick-wall",
         t("dynamics.hard_ceiling_prevents_any_peak_from_exceeding_th"), True, [
            Knob("limit_thresh", t("dynamics.ceiling_dbfs"), -12, 0, -1, 0.1, " dBFS"),
        ]),
    ]  # fmt: skip


class AudioDynamicsPage(Page):
    TOOL = ToolId.AUDIO_DYNAMICS
    #: the source and output boxes hold what 1.4 saved as src_var / out_var
    RECIPE_KEYS: ClassVar[dict[str, str]] = {"src_row.var": "src_var", "out_row.var": "out_var"}

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.controls: dict[str, DoubleVar] = {}  # every knob, by name (gate_thresh...)
        self.switches: dict[str, BooleanVar] = {}  # each stage on or off (gate_on...)
        self.eq_gains: list[DoubleVar] = []  # the EQ's bands, low to high
        for switch, _title, _icon, _hint, on, knobs in _stages():
            self.switches[switch] = BooleanVar(on)
            for k in knobs:
                var = DoubleVar(k.default)
                if k.name.startswith("eq"):
                    self.eq_gains.append(var)
                else:
                    self.controls[k.name] = var
        self._eq_vars = {
            i: (var, b.kind, b.freq)
            for i, (var, b) in enumerate(zip(self.eq_gains, EQ_BANDS, strict=True))
        }
        self._sample_rate, self._channels = 48000, 2
        self.src_var = StringVar()
        self.src_row = FileBox(self.src_var, kind="media", on_change=self._source_chosen)
        self.preset_var = StringVar(next(iter(VOICE_PRESETS.keys())))
        self.preset_var.trace_add("write", lambda *_: self._apply_preset())
        self.out_var = StringVar()
        self.out_row = SaveBox(
            self.out_var,
            kind="media",
            suggest=lambda: self.suggest_output(self.src_row.path, "dynamics"),
        )
        self.chain_note = Note()
        for var in [*self._knobs().values(), *self.switches.values()]:
            var.trace_add("write", lambda *_: self._update_filter_preview())
        self._update_filter_preview()
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_presets(self) -> list[str]:
        return list(VOICE_PRESETS.keys())

    def _g_stages(self) -> list[dict[str, Any]]:
        tips = {f"eq{i}": b.tip for i, b in enumerate(EQ_BANDS)}
        return [
            {
                "key": switch,
                "title": tidy(title),
                "icon": icon,
                "hint": hint,
                "knobs": [
                    {**k._asdict(), "label": tidy(k.label), "tip": tips.get(k.name, "")}
                    for k in knobs
                ],
            }
            for switch, title, icon, hint, _on, knobs in _stages()
        ]

    def _knobs(self) -> dict[str, DoubleVar]:
        """Every slider's Var by its knob's name (the EQ's as eq0..eq4)."""
        return {**self.controls, **{f"eq{i}": var for i, var in enumerate(self.eq_gains)}}

    def _g_knobs(self) -> dict[str, DoubleVar]:
        return self._knobs()

    def _g_switches(self) -> dict[str, BooleanVar]:
        return self.switches

    presetChoices = Property("QVariantList", _g_presets, constant=True)  # type: ignore[assignment]
    stages = Property("QVariantList", _g_stages, constant=True)  # type: ignore[assignment]
    knobVars = Property("QVariantMap", _g_knobs, constant=True)  # type: ignore[assignment]
    switchVars = Property("QVariantMap", _g_switches, constant=True)  # type: ignore[assignment]

    def _source_chosen(self, path: str) -> None:
        if not self.out_var.get():
            self.out_var.set(self.suggest_output(path, "dynamics"))
        self._update_filter_preview()

    # ── preset ──────────────────────────────────────────────────────────────
    def _apply_preset(self) -> None:
        p = VOICE_PRESETS.get(self.preset_var.get())
        if not p:
            return
        self.controls["gate_thresh"].set(p.gate_thresh)
        self.controls["gate_ratio"].set(p.gate_ratio)
        self.controls["comp_thresh"].set(p.comp_thresh)
        self.controls["comp_ratio"].set(p.comp_ratio)
        self.controls["comp_attack"].set(p.comp_attack)
        self.controls["comp_release"].set(p.comp_release)
        self.controls["limit_thresh"].set(p.limit_thresh)
        for i, gain in enumerate(p.eq):
            if i < len(EQ_BANDS):
                self._eq_vars[i][0].set(gain[1])
        self._update_filter_preview()

    # ── the filter ──────────────────────────────────────────────────────────
    def _build_filter(self) -> str:
        c, on = self.controls, self.switches
        eq = [
            (ftype, freq, max(-24.0, min(24.0, float(var.get()))))
            for var, ftype, freq in self._eq_vars.values()
        ]
        spec = dyn.Dynamics(
            cleanup=(c["highpass"].get(), c["lowpass"].get()) if on["cleanup_on"].get() else None,
            gate=dyn.Gate(
                c["gate_thresh"].get(),
                c["gate_ratio"].get(),
                c["gate_attack"].get(),
                c["gate_release"].get(),
            )
            if on["gate_on"].get()
            else None,
            eq=eq if on["eq_on"].get() else [],
            compressor=dyn.Compressor(
                c["comp_thresh"].get(),
                c["comp_ratio"].get(),
                c["comp_attack"].get(),
                c["comp_release"].get(),
                c["comp_makeup"].get(),
            )
            if on["comp_on"].get()
            else None,
            deesser=(float(c["deess_freq"].get()), float(c["deess_thresh"].get()))
            if on["deess_on"].get()
            else None,
            width=c["width"].get() if on["width_on"].get() else None,
            channels=self._channels,
            limit=c["limit_thresh"].get() if on["limit_on"].get() else None,
            sample_rate=self._sample_rate or 48000,
        )
        return dyn.dynamics_filter(spec)

    def _update_filter_preview(self) -> None:
        if not hasattr(self, "chain_note"):
            return  # still being made
        filt = self._build_filter()
        short = filt[:180] + "…" if len(filt) > 180 else filt
        self.chain_note.set(t("dynamics.filter_chain_short", short=short))

    def _probe_rate(self, src: str) -> ff.MediaInfo | None:
        info = ff.try_probe(src) if src else None
        self._sample_rate = (
            info.require_audio().sample_rate if info is not None and info.audio else 48000
        )
        self._channels = info.require_audio().channels if info is not None and info.audio else 2
        return info

    @Slot()
    def preview(self) -> None:
        """Listen to 12 seconds with the chain applied (no files left behind)."""
        src = self.src_var.get().strip()
        self._probe_rate(src)
        listen.preview_audio(src, self._build_filter())

    def _render(self) -> None:
        src = self.src_var.get().strip()
        info = common.check_source(self, src, need_video=False)
        if info is None:
            return
        self._probe_rate(src)
        out = self.out_var.get().strip() or self.suggest_output(src, "dynamics")
        out = self.confirm_output(out, [src])
        if not out:
            return
        self.out_var.set(out)
        cmd = audio_filter_cmd(src, self._build_filter(), out, info)
        self.log_line(t("log.dynamics.applying_audio_dynamics_chain"))
        self.run_ffmpeg(
            cmd,
            on_done=lambda rc: self.show_result(rc, out),
            duration=info.duration or None,
            output=out,
            inputs=[src],
            name="Audio Dynamics",
        )
