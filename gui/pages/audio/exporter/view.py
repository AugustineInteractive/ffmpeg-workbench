"""Audio Converter: what the QML shows that depends on the format chosen - its
note, whether it's lossy, the bitrates, VBR range, bit depths, FLAC's
compression - and every section's settings by a short name."""

from __future__ import annotations

from typing import Any, cast

from PySide6.QtCore import Property, QObject, Signal

from core.ops import audio_export as ae
from gui.pages.audio.exporter.panels import (
    CHANNEL_LAYOUTS,
    SAMPLE_RATES,
    EffectsPanel,
    FormatPanel,
    MetadataPanel,
    QualityPanel,
    SamplePanel,
    SizePanel,
    TrimPanel,
    fields,
)


class ExportView(QObject):
    page_part = True
    changed = Signal()

    def __init__(
        self,
        fmt: FormatPanel,
        quality: QualityPanel,
        panels: tuple[SamplePanel, TrimPanel, EffectsPanel, SizePanel, MetadataPanel],
    ) -> None:
        super().__init__()
        self._fmt, self._q = fmt, quality
        self._sample, self._trim, self._fx, self._limit, self._meta = panels

    def _spec(self) -> ae.FormatDef:
        return self._fmt.spec()

    def _g_note(self) -> str:
        return self._fmt.note()

    def _g_lossy(self) -> bool:
        return self._spec().lossy

    def _g_has_vbr(self) -> bool:
        return self._spec().vbr_flag is not None

    def _g_flac(self) -> bool:
        return self._fmt.value is ae.AudioFormat.FLAC

    def _g_bitrates(self) -> list[str]:
        return list(self._spec().bitrates)

    def _g_depths(self) -> list[str]:
        return list(self._spec().bit_depths)

    def _g_vbr(self) -> list[int]:
        return list(self._spec().vbr_range)

    def _g_comp(self) -> list[int]:
        return list(self._spec().compression_range)

    def _g_vbr_hint(self) -> str:
        lo, hi = self._spec().vbr_range
        ogg = self._spec().ext == ".ogg"
        return f"{lo} = {'worst' if ogg else 'best'}, {hi} = {'best' if ogg else 'smallest'}"

    note = Property(str, _g_note, notify=changed)  # type: ignore[assignment]
    lossy = Property(bool, _g_lossy, notify=changed)  # type: ignore[assignment]
    hasVbr = Property(bool, _g_has_vbr, notify=changed)  # type: ignore[assignment]
    flac = Property(bool, _g_flac, notify=changed)  # type: ignore[assignment]
    bitrates = Property("QVariantList", _g_bitrates, notify=changed)  # type: ignore[assignment]
    depths = Property("QVariantList", _g_depths, notify=changed)  # type: ignore[assignment]
    vbrRange = Property("QVariantList", _g_vbr, notify=changed)  # type: ignore[assignment]
    compRange = Property("QVariantList", _g_comp, notify=changed)  # type: ignore[assignment]
    vbrHint = Property(str, _g_vbr_hint, notify=changed)  # type: ignore[assignment]

    # ── the settings, by name ────────────────────────────────────────────────
    def _g_vars(self) -> dict[str, QObject]:
        q, s, tr, fx, lim, meta = (
            self._q, self._sample, self._trim, self._fx, self._limit, self._meta
        )  # fmt: skip
        return {
            "format": cast("QObject", self._fmt.box.text), "mode": q.mode, "bitrate": q.bitrate, "vbr": q.vbr,
            "depth": q.depth, "comp": q.comp, "rate": s.rate, "channels": s.channels,
            "start": tr.start, "end": tr.end, "fadeIn": fx.fade_in, "fadeOut": fx.fade_out,
            "volume": fx.volume, "speed": fx.speed, "norm": cast("QObject", fx.norm.text), "lufs": fx.lufs,
            "tp": fx.tp, "stripSilence": fx.strip_silence, "replayGain": fx.replay_gain,
            "limitOn": lim.on, "size": lim.size, "unit": cast("QObject", lim.unit.text),
            "stripMeta": meta.strip_meta, "stripArt": meta.strip_art, "copyMeta": meta.copy_meta,
            **{f"tag_{k}": v for k, v in meta.tags.items()},
        }  # fmt: skip

    def _g_lists(self) -> dict[str, Any]:
        return {
            "formats": self._fmt.box.labels,
            "norms": self._fx.norm.labels,
            "units": self._limit.unit.labels,
            "rates": list(SAMPLE_RATES),
            "channels": list(CHANNEL_LAYOUTS),
            "tags": [{"label": label, "key": f"tag_{key}"} for label, key in fields()],
        }

    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    lists = Property("QVariantMap", _g_lists, constant=True)  # type: ignore[assignment]
