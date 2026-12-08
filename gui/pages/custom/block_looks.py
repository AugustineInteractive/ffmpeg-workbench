"""Custom tabs: previews (a frame, the file playing, the source beside the result,
the sound's waveform, the file's facts), buttons, notes and the log.  A preview
shows the tab's main file, or the result once the actions have made one."""

from __future__ import annotations

import os
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot
from PySide6.QtGui import QGuiApplication

from core import custom_fields as cf
from core import ffmpeg as ff
from core import tasks
from core.custom_tabs import Button, Preview
from core.hardware import open_in_explorer, reveal_file
from core.i18n import t
from gui.kit.preview import Preview as FramePreview
from gui.pages.custom.blocks import BlockItem, shown

#: how many bars a waveform is drawn with
BARS = 400


class PreviewBlock(BlockItem):
    shownChanged = Signal()

    def build(self) -> None:
        self.show = Preview(str(self.option("show")) or Preview.FRAME.value)
        self.first = FramePreview(640, 360)
        self.second = FramePreview(480, 270)
        self._levels: list[float] = []
        self._facts = t("custom.preview.nothing")
        self.ctx.on_source(self._source)
        self.ctx.on_result(self._result)

    def _g_show(self) -> str:
        return self.show.value

    def brief(self) -> str:
        return t(dict(cf.PREVIEW_SHOWS)[self.show.value])

    def _g_first(self) -> QObject:
        return self.first

    def _g_second(self) -> QObject:
        return self.second

    def _g_levels(self) -> list[float]:
        return self._levels

    def _g_facts(self) -> str:
        return self._facts

    shows = Property(str, _g_show, constant=True)  # type: ignore[assignment]
    firstView = Property(QObject, _g_first, constant=True)  # type: ignore[assignment]
    secondView = Property(QObject, _g_second, constant=True)  # type: ignore[assignment]
    levels = Property("QVariantList", _g_levels, notify=shownChanged)  # type: ignore[assignment]
    facts = Property(str, _g_facts, notify=shownChanged)  # type: ignore[assignment]

    def position(self) -> float | None:
        return (
            self.first.position
            if self.show in (Preview.FRAME, Preview.PLAYER, Preview.COMPARE)
            else None
        )

    def _source(self, path: str) -> None:
        self._shown(path, result=False)

    def _result(self, path: str) -> None:
        self._shown(path, result=True)

    def _wanted(self, result: bool) -> bool:
        of = str(self.option("of") or "auto")
        if self.show is Preview.COMPARE:
            return True
        return of == "auto" or (of == "result") == result

    def _shown(self, path: str, *, result: bool) -> None:
        if not path or not os.path.isfile(path) or not self._wanted(result):
            return
        if self.show is Preview.COMPARE:
            if not result:  # a new file: the old result no longer belongs to it
                self.second.clear()
            self._load(self.second if result else self.first, path, result=result)
        elif self.show in (Preview.FRAME, Preview.PLAYER):
            self._load(self.first, path, result=result)
        elif self.show is Preview.WAVEFORM:
            tasks.submit(lambda: _peaks(path), on_done=self._drawn, name="CustomWave")
        else:
            tasks.submit(lambda: _facts(path), on_done=self._told, name="CustomFacts")

    def _load(self, view: FramePreview, path: str, *, result: bool) -> None:
        info = ff.try_probe(path)
        length = info.duration if info else 0.0
        if result:
            at = max(0.0, self.first.position - self.ctx.result_from)
        else:
            at = self.first.position if self.first.path == path else round(length * 0.25, 2)
        view.load(path, length, at)

    def _drawn(self, levels: list[float]) -> None:
        self._levels = levels
        self.shownChanged.emit()

    def _told(self, text: str) -> None:
        self._facts = text
        self.shownChanged.emit()

    def close(self) -> None:
        self.first.stop()
        self.second.stop()


def _peaks(path: str) -> list[float]:
    from core.timeline_media import peaks

    levels = peaks(path, timeout=120)
    if not levels:
        return []
    step = max(1, len(levels) // BARS)
    return [max(levels[i : i + step]) for i in range(0, len(levels), step)][:BARS]


def _facts(path: str) -> str:
    info = ff.try_probe(path, use_cache=False)
    if info is None:
        return t("custom.preview.unreadable")
    lines = [
        os.path.basename(path),
        f"{ff.format_time(info.duration)}  ·  {info.size / 1e6:.1f} MB  ·  {info.format_name}",
    ]
    for s in info.streams:
        bits: list[Any] = [s.type or "?", s.codec or "?"]
        if s.type == "video":
            bits.append(f"{s.width}x{s.height}")
        lines.append("  " + "  ".join(str(b) for b in bits))
    return "\n".join(lines)


class ButtonsBlock(BlockItem):
    def _g_buttons(self) -> list[dict[str, Any]]:
        wanted = [str(b) for b in list(self.option("buttons") or [])]
        return [
            {"id": b.value, "text": shown(key), "main": b is Button.RUN}
            for b, key in cf.BUTTONS
            if b.value in wanted
        ]

    buttons = Property("QVariantList", _g_buttons, constant=True)  # type: ignore[assignment]

    def brief(self) -> str:
        return " · ".join(b["text"] for b in self._g_buttons())

    @Slot(str)
    def press(self, which: str) -> None:
        button = Button(which)
        if button is Button.RUN:
            self.ctx.run("")
        elif button is Button.RUN_ONE:
            self.ctx.run(str(self.option("block")))
        elif button is Button.PREVIEW:
            self.ctx.try_out()
        elif button is Button.CANCEL:
            self.ctx.cancel()
        elif button is Button.COPY_COMMANDS:
            self._copy_commands()
        else:
            self._open(button)

    def _copy_commands(self) -> None:
        text = self.ctx.commands()
        if text:
            QGuiApplication.clipboard().setText(text)
            self.ctx.log(t("custom.copied"))
            self.ctx.log(text)

    def _open(self, button: Button) -> None:
        made = self.ctx.result or self.ctx.output()
        if button is Button.OPEN_FOLDER:
            if made and os.path.exists(made):
                reveal_file(made)
            elif made and os.path.isdir(os.path.dirname(made)):
                open_in_explorer(os.path.dirname(made))
        elif made and os.path.exists(made):
            open_in_explorer(made)


class NoteBlock(BlockItem):
    """The person's own words: how the tab is used, what it's for."""

    def _g_text(self) -> str:
        return str(self.option("text"))

    text = Property(str, _g_text, constant=True)  # type: ignore[assignment]

    def brief(self) -> str:
        return str(self.option("text")).split("\n")[0]


class LogBlock(BlockItem):
    def _g_lines(self) -> int:
        try:
            return max(2, min(40, int(self.option("lines") or 8)))
        except ValueError:
            return 8

    def _g_log(self) -> QObject:
        return self.ctx.page.log

    lines = Property(int, _g_lines, constant=True)  # type: ignore[assignment]
    logPart = Property(QObject, _g_log, constant=True)  # type: ignore[assignment]
