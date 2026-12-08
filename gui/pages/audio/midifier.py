"""gui/pages/audio/midifier.py - MIDIfier

Three stages (no Python packages needed - see core/midi.py):
  1. Audio -> MIDI   an FFmpeg semitone filter bank, then piano-roll note picking
  2. MIDI  -> WAV    FluidSynth with a General MIDI SoundFont
  3. WAV   -> MP3    FFmpeg (or WAV / FLAC / M4A by the output's name)
A .mid/.midi source skips stage 1 (plain MIDI rendering).
"""

from __future__ import annotations

import os
from typing import ClassVar

from PySide6.QtCore import Property, QObject, Slot

from core import ffmpeg as ff
from core import midi, tasks
from core.i18n import t, t_or
from core.ops import midify as md
from core.ops.shared import AUDIO_ONLY_EXTS
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.note import Note
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import BooleanVar, StringVar

#: every General MIDI instrument, by its number
_PROGRAMS = [f"{n} - {name}" for n, name in enumerate(midi.GM_PROGRAMS)]


class MidiOptions(QObject):
    """The instrument the notes play on, the level and sample rate of the sound,
    saving the MIDI file too, how sure and how long a note must be, and one note
    at a time (a melody) or chords."""

    page_part = True

    def __init__(self) -> None:
        super().__init__()
        self.program = StringVar("0 - Acoustic Grand Piano")
        self.gain = StringVar("1.0")
        self.rate = StringVar("44100")
        self.save_midi = BooleanVar(False)
        self.note_thresh = StringVar("0.5")
        self.min_note = StringVar("0.05")
        self.melody = BooleanVar(False)

    def _g_vars(self) -> dict[str, QObject]:
        return {
            "program": self.program,
            "gain": self.gain,
            "rate": self.rate,
            "saveMidi": self.save_midi,
            "noteThresh": self.note_thresh,
            "minNote": self.min_note,
            "melody": self.melody,
        }

    def _g_programs(self) -> list[str]:
        return list(_PROGRAMS)

    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    programs = Property("QVariantList", _g_programs, constant=True)  # type: ignore[assignment]


class MidifierPage(Page):
    TOOL = ToolId.MIDIFIER
    #: the boxes hold what 1.4 saved as src_var / out_var
    RECIPE_KEYS: ClassVar[dict[str, str]] = {"src_row.var": "src_var", "out_row.var": "out_var"}

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.file_path = ""
        self._deps_ok = False
        self._fs_path: str | None = None  # resolved fluidsynth path
        self._sf2_path: str | None = None  # resolved soundfont path
        self.deps = Note(t("midifier.checking_deps"))
        self.src_var = StringVar()
        self.src_row = FileBox(self.src_var, kind="any", on_change=self._source_chosen)
        self.options = MidiOptions()
        self.out_var = StringVar()
        self.out_row = SaveBox(self.out_var, kind="audio", ext=".mp3")
        tasks.submit(self._check_deps, name="MidiDeps")
        self.main_action = self._run

    def _g_steps(self) -> list[dict[str, str]]:
        return [
            {"num": "1", "title": t("midifier.step1_title"), "desc": t("midifier.step1_desc")},
            {"num": "2", "title": t("midifier.step2_title"), "desc": t("midifier.step2_desc")},
            {"num": "3", "title": t("midifier.step3_title"), "desc": t("midifier.step3_desc")},
        ]

    steps = Property("QVariantList", _g_steps, constant=True)  # type: ignore[assignment]

    def _source_chosen(self, path: str) -> None:
        self.file_path = path
        if not self.out_var.get():
            self.out_var.set(os.path.splitext(path)[0] + "_midified.mp3")

    # ── what's needed ───────────────────────────────────────────────────────
    def _check_deps(self) -> None:
        """Find FluidSynth and a SoundFont (worker thread)."""
        status = [
            "✓  " + t_or("midifier.dep_builtin", "Audio → MIDI: built in (FFmpeg filter bank)")
        ]
        self._fs_path = midi.find_fluidsynth()
        if self._fs_path:
            status.append(f"✓  FluidSynth: {self._fs_path}")
        else:
            status.append(
                "✗  "
                + t_or(
                    "midifier.dep_no_fluidsynth",
                    "FluidSynth not found - on Linux install the 'fluidsynth' package",
                )
            )
        if not (self._sf2_path and os.path.isfile(self._sf2_path)):
            fonts = midi.find_soundfonts()
            self._sf2_path = fonts[0] if fonts else None
        if self._sf2_path:
            status.append(f"✓  SoundFont: {os.path.basename(self._sf2_path)}")
        else:
            status.append(
                "✗  " + t_or("midifier.dep_no_soundfont", "No SoundFont found - choose a .sf2 file")
            )
        ok = bool(self._fs_path and self._sf2_path)
        self._deps_ok = ok
        self.deps.set("\n".join(status), "ok" if ok else "bad")

    @Slot()
    def chooseSoundfont(self) -> None:
        p = dialogs.ask_open("soundfont", title=t("midifier.choose_a_soundfont"))
        if p:
            self._sf2_path = p
            tasks.submit(self._check_deps, name="MidiDeps")

    # ── run ─────────────────────────────────────────────────────────────────
    def _audio_source(self, src: str) -> ff.MediaInfo | None:
        """*src*'s details when it has sound (else says why)."""
        info = common.check_source(self, src, need_video=False)
        if info is not None and not info.has_audio:
            dialogs.showwarning(t("common.warning"), t("voice_changer.this_file_has_no_audio"))
            return None
        return info

    def _player(self) -> tuple[str, str] | None:
        """(FluidSynth, SoundFont) when both are here (else says what's missing)."""
        if self._fs_path and self._sf2_path:
            return self._fs_path, self._sf2_path
        missing = (
            "On Linux, install the 'fluidsynth' package."
            if not self._fs_path
            else "Choose a SoundFont (.sf2) file."
        )
        dialogs.showwarning(
            t("midifier.missing_deps"),
            "FluidSynth and a SoundFont are needed to play the notes back.\n\n" + missing,
        )
        return None

    def _settings(self) -> md.Settings | None:
        o = self.options
        try:
            threshold = common.number(
                o.note_thresh.get() or "0.5", t("midifier.note_threshold"), 0.05, 0.99
            )
            min_dur = common.number(
                o.min_note.get() or "0.05", t("midifier.minimum_note_length"), 0.01, 5
            )
            gain = common.number(o.gain.get() or "0.6", t("midifier.gain"), 0.05, 5)
            rate = int(
                common.number(o.rate.get() or "44100", t("midifier.sample_rate_2"), 8000, 192000)
            )
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return None
        program = int(o.program.get().split(" - ")[0] or 0)
        return md.Settings(threshold, min_dur, gain, rate, program, o.melody.get())

    def _run(self) -> None:
        typed = self.src_var.get().strip()
        if typed and os.path.isfile(typed):
            self.file_path = typed
        src = self.file_path
        if not src or not os.path.isfile(src):
            dialogs.showwarning(t("midifier.no_input"), t("midifier.no_input"))
            return
        is_midi = src.lower().endswith((".mid", ".midi"))
        info = None if is_midi else self._audio_source(src)
        player = self._player() if is_midi or info is not None else None
        if player is None:
            return
        settings = self._settings()
        if settings is None:
            return
        out = self.out_var.get().strip() or self.suggest_output(src, "midified", ".mp3")
        if not out.lower().endswith(AUDIO_ONLY_EXTS):
            out = os.path.splitext(out)[0] + ".mp3"
        out = self.confirm_output(out, [src], default_ext=".mp3")
        if not out:
            return
        self.out_var.set(out)
        fs_exe, sf2 = player
        length = info.duration if info else None
        save_midi = self.options.save_midi.get() and not is_midi
        job = md.MidifyJob(src, out, is_midi, save_midi, fs_exe, sf2, length, settings)
        self.log_line(t("midifier.starting"), "info")
        common.queue_job(
            self,
            common.Job(name="MIDIfier", out=out, work=job.run, duration=length, inputs=[src]),
        )
