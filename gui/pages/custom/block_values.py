"""Custom tabs: where the file comes from, where the result goes, and the values
the actions use by name ({value:name}) - a slider, a number, a choice, words, a
tick box, a file, a time range."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Property, QObject

from core import custom_fields as cf
from core.i18n import t
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, SaveBox
from gui.kit.var import BooleanVar, DoubleVar, StringVar
from gui.pages.custom.blocks import BlockItem, number, plain, shown


class SourceBlock(BlockItem):
    """A file to work on: the first is the tab's main file ({source}), any more
    are {source2}, {source3}..."""

    def build(self) -> None:
        kind = str(self.option("kind")) or "video"
        self.row = FileBox(kind=kind if kind != "any" else "any", on_change=self._chosen)
        self._told = ""

    def _chosen(self, path: str) -> None:
        if path == self.ctx.main_source() and path != self._told:
            self._told = path
            self.ctx.source_changed(path)

    def _g_box(self) -> QObject:
        return self.row

    def _g_label(self) -> str:
        kind = str(self.option("kind")) or "video"
        return shown("common.source_video") if kind == "video" else shown("custom.field.file")

    box = Property(QObject, _g_box, constant=True)  # type: ignore[assignment]
    label = Property(str, _g_label, constant=True)  # type: ignore[assignment]

    def value(self) -> str:
        return self.row.path

    def brief(self) -> str:
        kinds = dict(cf.SOURCE_KINDS)
        return t(kinds.get(str(self.option("kind")), "custom.kind.any"))

    def set(self, path: str) -> None:
        self.row.set(path)
        self.row.flush()

    def set_value(self, text: str) -> None:
        if text:
            self.set(text)


class OutputBlock(BlockItem):
    """Where the result is saved ({output})."""

    def build(self) -> None:
        #: how the result is encoded when a tool (not the person's own command) makes it
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9"))
        self.row = SaveBox(suggest=self.ctx.suggest)
        self.ctx.on_source(self._new_source)

    def _new_source(self, _path: str) -> None:
        self.row.set(self.ctx.suggest())

    def brief(self) -> str:
        return str(self.option("ext") or ".mp4")

    def _g_box(self) -> QObject:
        return self.row

    def _g_encoder(self) -> QObject:
        return self.encoder

    box = Property(QObject, _g_box, constant=True)  # type: ignore[assignment]
    encoderPart = Property(QObject, _g_encoder, constant=True)  # type: ignore[assignment]

    def value(self) -> str:
        return self.row.path

    def set(self, path: str) -> None:
        self.row.set(path)

    def set_value(self, text: str) -> None:
        if text:
            self.row.set(text)


class TimeRangeBlock(BlockItem):
    """A start and an end ({start}, {end}): seconds or H:MM:SS."""

    def build(self) -> None:
        self.start = StringVar(str(self.option("start")))
        self.end = StringVar(str(self.option("end")))

    def _g_start(self) -> QObject:
        return self.start

    def _g_end(self) -> QObject:
        return self.end

    startVar = Property(QObject, _g_start, constant=True)  # type: ignore[assignment]
    endVar = Property(QObject, _g_end, constant=True)  # type: ignore[assignment]

    def value(self) -> str:
        return f"{self.start.get().strip()}|{self.end.get().strip()}"

    def set_value(self, text: str) -> None:
        start, _sep, end = text.partition("|")
        self.start.set(start)
        self.end.set(end)


class _ValueBlock(BlockItem):
    """A value held in one Var (``variable`` for QML)."""

    var: Any

    def _g_var(self) -> QObject:
        return self.var

    variable = Property(QObject, _g_var, constant=True)  # type: ignore[assignment]


class SliderBlock(_ValueBlock):
    def build(self) -> None:
        self.low = number(self.option("low"), 0.0)
        self.high = number(self.option("high"), 100.0)
        if self.high <= self.low:
            self.high = self.low + 1
        self.step_by = number(self.option("step"), 1.0) or 1.0
        start = min(self.high, max(self.low, number(self.option("start"), self.low)))
        self.var = DoubleVar(start)

    def _g_low(self) -> float:
        return self.low

    def _g_high(self) -> float:
        return self.high

    def _g_step(self) -> float:
        return self.step_by

    lowest = Property(float, _g_low, constant=True)  # type: ignore[assignment]
    highest = Property(float, _g_high, constant=True)  # type: ignore[assignment]
    stepBy = Property(float, _g_step, constant=True)  # type: ignore[assignment]

    def value(self) -> str:
        return plain(float(self.var.get()))

    def set_value(self, text: str) -> None:
        self.var.set(number(text, float(self.var.get())))


class NumberBlock(_ValueBlock):
    def build(self) -> None:
        self.var = StringVar(plain(number(self.option("start"), 0.0)))

    def value(self) -> str:
        return str(self.var.get()).strip()

    def set_value(self, text: str) -> None:
        self.var.set(text)


class ChoiceBlock(_ValueBlock):
    def _choices(self) -> list[tuple[str, str]]:
        """(shown, value) for each line: "Shown = value", or the same for both."""
        out: list[tuple[str, str]] = []
        for line in str(self.option("choices")).splitlines():
            shown, sep, value = line.partition("=")
            if line.strip():
                out.append((shown.strip(), (value if sep else shown).strip()))
        return out or [("-", "")]

    def build(self) -> None:
        self._map = dict(self._choices())
        self.var = StringVar(next(iter(self._map)))

    def _g_names(self) -> list[str]:
        return list(self._map)

    names = Property("QVariantList", _g_names, constant=True)  # type: ignore[assignment]

    def value(self) -> str:
        shown = str(self.var.get())
        return self._map.get(shown, shown)

    def set_value(self, text: str) -> None:
        shown = next((k for k, v in self._map.items() if v == text), None)
        if shown is not None:
            self.var.set(shown)


class TextBlock(_ValueBlock):
    def build(self) -> None:
        self.var = StringVar(str(self.option("start")))

    def value(self) -> str:
        return str(self.var.get())

    def set_value(self, text: str) -> None:
        self.var.set(text)


class CheckBlock(_ValueBlock):
    def build(self) -> None:
        self.var = BooleanVar(bool(self.option("start")))

    def value(self) -> str:
        return str(self.option("on") if self.var.get() else self.option("off"))

    def set_value(self, text: str) -> None:
        self.var.set(text == str(self.option("on")))


class FileBlock(BlockItem):
    """A file the actions use by name (a logo, a LUT, subtitles...)."""

    def build(self) -> None:
        self.row = FileBox(kind="any", describe=False)

    def _g_box(self) -> QObject:
        return self.row

    box = Property(QObject, _g_box, constant=True)  # type: ignore[assignment]

    def value(self) -> str:
        return self.row.path

    def set_value(self, text: str) -> None:
        if text:
            self.row.set(text)
