"""Audio Converter: the sections - format, quality (bitrate, VBR, bit depth,
FLAC's compression), sample rate, trim, effects (fades, volume, speed,
normalising, silence, ReplayGain), size limit and metadata.  Each owns its
settings (with 1.4's names) and reads them into plain values;
core/ops/audio_export.py checks them."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum

from core.i18n import Choices, t, t_or
from core.ops import audio_export as ae
from gui.kit.var import BooleanVar, IntVar, StringVar
from gui.kit.widgets import ChoiceBox

CHANNEL_LAYOUTS = Choices(
    "exporter.channels",
    {
        "Auto (keep original)": "",
        "Mono": "1",
        "Stereo": "2",
        "Stereo - Pro Logic II (surround in the stereo)": "dpl2",
        "2.1 (3ch)": "3",
        "4.0 Quad": "4",
        "5.0 Surround": "5",
        "5.1 Surround": "6",
        "7.1 Surround": "8",
    },
)


class SizeUnit(StrEnum):
    KB = "KB"
    MB = "MB"


#: the sample-rate drop-down: what it shows -> the rate ("" = the source's)
SAMPLE_RATES = {"Auto": ""} | {
    f"{r} Hz": str(r)
    for r in (8000, 11025, 16000, 22050, 32000, 44100, 48000, 88200, 96000, 176400, 192000)
}


class FormatPanel:
    """The format, and whether it's lossy or lossless."""

    def __init__(self) -> None:
        self.box = ChoiceBox({f: ae.FORMAT_LABELS[f.value] for f in ae.FORMATS}, ae.AudioFormat.MP3)

    @property
    def value(self) -> ae.AudioFormat:
        return self.box.value

    def spec(self) -> ae.FormatDef:
        return ae.FORMAT_DEFS[self.box.value]

    def note(self) -> str:
        fmt = self.box.value
        if self.spec().lossy:
            return t("exporter.lossy_note")
        if fmt in (ae.AudioFormat.WAV, ae.AudioFormat.AIFF):
            return t("exporter.lossless_uncompressed")
        return t("exporter.lossless_compressed")


class QualityPanel:
    """CBR or VBR with the bitrate or VBR quality for lossy formats; the bit depth
    (and FLAC's compression) for lossless ones."""

    def __init__(self, fmt: FormatPanel) -> None:
        self._fmt = fmt
        self.mode = StringVar("CBR")
        self.bitrate = StringVar("320k")
        self.vbr = IntVar(2)
        self.depth = StringVar("16-bit")
        self.comp = IntVar(5)

    def toggle(self) -> None:
        """The format or mode changed: its own defaults (as 1.4 did)."""
        fd = self._fmt.spec()
        if fd.lossy:
            self.bitrate.set(fd.default_br)
            if fd.vbr_flag is None:
                self.mode.set("CBR")
            elif self.mode.get() == "VBR":
                self.vbr.set(fd.vbr_default)
            return
        if fd.bit_depths:
            self.depth.set(fd.default_depth)
        if self._fmt.value is ae.AudioFormat.FLAC:
            self.comp.set(fd.compression_default)

    def rate(self) -> tuple[str | None, str | None]:
        """(VBR quality, bitrate) for a lossy format with no size limit."""
        if self.mode.get() == "VBR" and self._fmt.spec().vbr_flag:
            return str(self.vbr.get()), None
        return None, self.bitrate.get()

    def depth_value(self) -> str:
        """A lossless format's sample format ("" for lossy ones)."""
        fd = self._fmt.spec()
        return "" if fd.lossy else fd.bit_depths.get(self.depth.get(), "")

    def compression(self) -> str:
        return str(self.comp.get()) if self._fmt.value is ae.AudioFormat.FLAC else "5"


class SamplePanel:
    """The sample rate and channel layout ("Auto" keeps the source's)."""

    def __init__(self) -> None:
        self.rate = StringVar("Auto")
        self.channels = StringVar(CHANNEL_LAYOUTS.label("Auto (keep original)"))

    def sample_rate(self) -> str:
        return SAMPLE_RATES.get(self.rate.get(), "")

    def layout(self) -> str:
        return CHANNEL_LAYOUTS.get(self.channels.get()) or ""


class TrimPanel:
    """Keep only from a start to an end (blank: the whole file)."""

    def __init__(self) -> None:
        self.start = StringVar("")
        self.end = StringVar("")

    def span(self) -> tuple[float, float | None]:
        return ae.span(self.start.get(), self.end.get())


class EffectsPanel:
    """Fades, a volume change, the speed, loudness or peak normalising, silence
    trimmed from the ends, and ReplayGain tags."""

    def __init__(self) -> None:
        self.fade_in = StringVar("0")
        self.fade_out = StringVar("0")
        self.volume = StringVar("0")
        self.speed = StringVar("1")
        self.norm = ChoiceBox(
            {n: ae.NORMALISE_LABELS[n.value] for n in ae.NORMALISE}, ae.Normalise.NONE
        )
        self.lufs = StringVar("-16.0")
        self.tp = StringVar("-1.5")
        self.strip_silence = BooleanVar(False)
        self.replay_gain = BooleanVar(False)

    def levels(self) -> tuple[float, float]:
        """(loudness target, true peak or peak level) for the normalising chosen."""
        norm = self.norm.value
        if norm is ae.Normalise.LOUDNESS:
            lufs = ae.number(self.lufs.get(), t("exporter.target_loudness"), -70, -5)
            return lufs, ae.number(self.tp.get(), t("exporter.true_peak_2"), -9, 0)
        if norm is ae.Normalise.PEAK:
            return -16.0, ae.number(self.tp.get(), t("exporter.peak_level"), -20, 0)
        return -16.0, -1.0


class SizePanel:
    """Aim at a file size: the bitrate is worked out from the length (lossy only)."""

    def __init__(self) -> None:
        self.on = BooleanVar(False)
        self.size = StringVar("10")
        self.unit = ChoiceBox({u: u.value for u in SizeUnit}, SizeUnit.MB)

    def size_bytes(self) -> float:
        unit = 1024 * 1024 if self.unit.value is SizeUnit.MB else 1024
        return ae.number(self.size.get(), t("exporter.maximum_size"), 0.001, 1e6) * unit


def fields() -> list[tuple[str, str]]:
    """(label, tag) of the metadata boxes."""
    return [
        (t_or("exporter.title", "Title"), "title"),
        (t_or("exporter.artist", "Artist"), "artist"),
        (t_or("exporter.album", "Album"), "album"),
        (t_or("exporter.genre", "Genre"), "genre"),
        (t_or("exporter.year", "Year"), "date"),
        (t_or("exporter.track", "Track #"), "track"),
        (t_or("exporter.comment", "Comment"), "comment"),
    ]


class MetadataPanel:
    """The tags to write (blank ones filled from the source's), and whether the
    source's tags and cover picture are kept."""

    def __init__(self) -> None:
        self.tags: dict[str, StringVar] = {key: StringVar("") for _label, key in fields()}
        self.strip_meta = BooleanVar(False)
        self.strip_art = BooleanVar(False)
        self.copy_meta = BooleanVar(True)

    def written(self) -> dict[str, str]:
        """The tags typed (blank ones left out)."""
        return {k: v.get().strip() for k, v in self.tags.items() if v.get().strip()}

    def fill_blanks(self, tags: Mapping[str, object]) -> None:
        """The source's *tags* into the boxes still empty (any thread)."""
        for key, var in self.tags.items():
            val = tags.get(key, tags.get(key.upper(), ""))
            if val and not var.get():
                var.set(str(val))
