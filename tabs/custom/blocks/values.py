"""Custom tabs: values the actions use by name ({value:name}) - a slider, a
number, a choice, words, a tick box, or a file."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import ClassVar

from core.i18n import t
from core.scaling import px
from tabs.custom.blocks.base import LABEL, NAME, BlockView, Field
from tabs.widgets import FileRow


def _number(text: object, fallback: float) -> float:
    try:
        return float(str(text))
    except ValueError:
        return fallback


def _plain(x: float) -> str:
    """A number as FFmpeg reads it: no ".0" on whole numbers."""
    return str(int(x)) if float(x).is_integer() else f"{x:g}"


class SliderView(BlockView):
    TITLE: ClassVar[str] = "custom.block.slider"
    FIELDS: ClassVar[tuple[Field, ...]] = (
        LABEL,
        NAME,
        Field("low", "custom.field.low", "float", 0.0),
        Field("high", "custom.field.high", "float", 100.0),
        Field("step", "custom.field.step", "float", 1.0),
        Field("start", "custom.field.default", "float", 50.0),
    )

    def build(self, box: tk.LabelFrame) -> None:
        low = _number(self.option("low"), 0.0)
        high = _number(self.option("high"), 100.0)
        if high <= low:
            high = low + 1
        self.var = tk.DoubleVar(value=min(high, max(low, _number(self.option("start"), low))))
        tk.Scale(
            box,
            variable=self.var,
            from_=low,
            to=high,
            resolution=_number(self.option("step"), 1.0) or 1.0,
            orient="horizontal",
            length=px(320),
        ).pack(side="left")

    def value(self) -> str:
        return _plain(float(self.var.get()))

    def set_value(self, text: str) -> None:
        self.var.set(_number(text, float(self.var.get())))


class NumberView(BlockView):
    TITLE: ClassVar[str] = "custom.block.number"
    FIELDS: ClassVar[tuple[Field, ...]] = (
        LABEL,
        NAME,
        Field("start", "custom.field.default", "float", 0.0),
        Field("low", "custom.field.low", "float", -1e9),
        Field("high", "custom.field.high", "float", 1e9),
        Field("step", "custom.field.step", "float", 1.0),
    )

    def build(self, box: tk.LabelFrame) -> None:
        self.var = tk.StringVar(value=_plain(_number(self.option("start"), 0.0)))
        ttk.Spinbox(
            box,
            textvariable=self.var,
            from_=_number(self.option("low"), -1e9),
            to=_number(self.option("high"), 1e9),
            increment=_number(self.option("step"), 1.0) or 1.0,
            width=12,
        ).pack(side="left")

    def value(self) -> str:
        return self.var.get().strip()

    def set_value(self, text: str) -> None:
        self.var.set(text)


class ChoiceView(BlockView):
    TITLE: ClassVar[str] = "custom.block.choice"
    FIELDS: ClassVar[tuple[Field, ...]] = (
        LABEL,
        NAME,
        Field(
            "choices",
            "custom.field.choices",
            "lines",
            "fast\nmedium\nslow",
            hint="custom.field.choices_hint",
        ),
    )

    def _choices(self) -> list[tuple[str, str]]:
        """(shown, value) for each line: "Shown = value", or the same for both."""
        out: list[tuple[str, str]] = []
        for line in str(self.option("choices")).splitlines():
            shown, sep, value = line.partition("=")
            if line.strip():
                out.append((shown.strip(), (value if sep else shown).strip()))
        return out or [("-", "")]

    def build(self, box: tk.LabelFrame) -> None:
        self._map = dict(self._choices())
        names = list(self._map)
        self.var = tk.StringVar(value=names[0])
        ttk.Combobox(box, textvariable=self.var, values=names, state="readonly", width=30).pack(
            side="left"
        )

    def value(self) -> str:
        return self._map.get(self.var.get(), self.var.get())

    def set_value(self, text: str) -> None:
        shown = next((k for k, v in self._map.items() if v == text), None)
        if shown is not None:
            self.var.set(shown)


class TextView(BlockView):
    TITLE: ClassVar[str] = "custom.block.text"
    FIELDS: ClassVar[tuple[Field, ...]] = (LABEL, NAME, Field("start", "custom.field.default"))

    def build(self, box: tk.LabelFrame) -> None:
        self.var = tk.StringVar(value=str(self.option("start")))
        tk.Entry(box, textvariable=self.var, width=50).pack(side="left", fill="x", expand=True)

    def value(self) -> str:
        return self.var.get()

    def set_value(self, text: str) -> None:
        self.var.set(text)


class CheckView(BlockView):
    TITLE: ClassVar[str] = "custom.block.check"
    FIELDS: ClassVar[tuple[Field, ...]] = (
        LABEL,
        NAME,
        Field("on", "custom.field.on_value", "text", "1"),
        Field("off", "custom.field.off_value", "text", "0"),
        Field("start", "custom.field.ticked", "bool", False),
    )

    def build(self, box: tk.LabelFrame) -> None:
        self.var = tk.BooleanVar(value=bool(self.option("start")))
        tk.Checkbutton(box, text=self.title(), variable=self.var).pack(side="left")

    def value(self) -> str:
        return str(self.option("on") if self.var.get() else self.option("off"))

    def set_value(self, text: str) -> None:
        self.var.set(text == str(self.option("on")))


class FileValueView(BlockView):
    """A file the actions use by name (a logo, a LUT, subtitles...)."""

    TITLE: ClassVar[str] = "custom.block.file"
    FIELDS: ClassVar[tuple[Field, ...]] = (LABEL, NAME)

    def build(self, box: tk.LabelFrame) -> None:
        self.row = FileRow(box, t("custom.field.file"), kind="any")
        self.row.pack(fill="x")

    def value(self) -> str:
        return self.row.path

    def set_value(self, text: str) -> None:
        if text:
            self.row.set(text)
