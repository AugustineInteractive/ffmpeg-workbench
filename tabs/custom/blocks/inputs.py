"""Custom tabs: where the file comes from, where the result goes, and a time range."""

from __future__ import annotations

import tkinter as tk
from typing import ClassVar

from core.i18n import t
from core.scaling import px
from tabs.custom.blocks.base import LABEL, BlockView, Field
from tabs.widgets import EncoderPanel, FileRow, SaveRow

_KINDS = (
    ("video", "custom.kind.video"),
    ("audio", "custom.kind.audio"),
    ("image", "custom.kind.image"),
    ("any", "custom.kind.any"),
)


class SourceView(BlockView):
    """A file to work on: the first is the tab's main file ({source}), any more
    are {source2}, {source3}..."""

    TITLE: ClassVar[str] = "custom.block.source"
    FIELDS: ClassVar[tuple[Field, ...]] = (
        LABEL,
        Field("kind", "custom.field.kind", "choice", "video", _KINDS),
    )

    def build(self, box: tk.LabelFrame) -> None:
        kind = str(self.option("kind")) or "video"
        self.row = FileRow(
            box,
            t("common.source_video") if kind == "video" else t("custom.field.file"),
            kind=kind,
            on_change=self._chosen,
        )
        self.row.pack(fill="x")

    def _chosen(self, path: str) -> None:
        if path == self.ctx.main_source():
            self.ctx.source_changed(path)

    def value(self) -> str:
        return self.row.path

    def set(self, path: str) -> None:
        self.row.set(path)

    def set_value(self, text: str) -> None:
        if text:
            self.row.set(text)


class OutputView(BlockView):
    """Where the result is saved ({output})."""

    TITLE: ClassVar[str] = "custom.block.output"
    FIELDS: ClassVar[tuple[Field, ...]] = (LABEL, Field("ext", "custom.field.ext", "ext", ".mp4"))

    def build(self, box: tk.LabelFrame) -> None:
        #: how the result is encoded when a tool (not the person's own command) makes it
        self.encoder = EncoderPanel(box, codecs=("h264", "hevc", "av1", "vp9"))
        self.encoder.pack(anchor="w")
        self.row = SaveRow(
            box, t("common.output_file"), ext=self.ctx.out_ext, suggest=self.ctx.suggest
        )
        self.row.pack(fill="x", pady=px(6, 0))
        self.ctx.on_source(self._new_source)

    def _new_source(self, _path: str) -> None:
        self.row.set(self.ctx.suggest())

    def value(self) -> str:
        return self.row.path

    def set(self, path: str) -> None:
        self.row.set(path)

    def set_value(self, text: str) -> None:
        if text:
            self.row.set(text)


class TimeRangeView(BlockView):
    """A start and an end ({start}, {end}): seconds or H:MM:SS."""

    TITLE: ClassVar[str] = "custom.block.time_range"
    FIELDS: ClassVar[tuple[Field, ...]] = (
        LABEL,
        Field("start", "custom.field.start", "text", "0"),
        Field("end", "custom.field.end", "text", ""),
    )

    def build(self, box: tk.LabelFrame) -> None:
        self.start = tk.StringVar(value=str(self.option("start")))
        self.end = tk.StringVar(value=str(self.option("end")))
        for label, var in (
            (t("custom.field.start"), self.start),
            (t("custom.field.end"), self.end),
        ):
            tk.Label(box, text=label).pack(side="left")
            tk.Entry(box, textvariable=var, width=12).pack(side="left", padx=px(4, 14))

    def value(self) -> str:
        return f"{self.start.get().strip()}|{self.end.get().strip()}"

    def set_value(self, text: str) -> None:
        start, _sep, end = text.partition("|")
        self.start.set(start)
        self.end.set(end)
