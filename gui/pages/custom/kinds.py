"""Custom tabs: the block item made for each kind of block."""

from __future__ import annotations

from core.custom_tabs import BlockKind
from gui.pages.custom.block_actions import CommandBlock, PythonBlock, ToolBlock
from gui.pages.custom.block_looks import ButtonsBlock, LogBlock, NoteBlock, PreviewBlock
from gui.pages.custom.block_values import (
    CheckBlock,
    ChoiceBlock,
    FileBlock,
    NumberBlock,
    OutputBlock,
    SliderBlock,
    SourceBlock,
    TextBlock,
    TimeRangeBlock,
)
from gui.pages.custom.blocks import BlockItem

KINDS: dict[BlockKind, type[BlockItem]] = {
    BlockKind.SOURCE: SourceBlock,
    BlockKind.OUTPUT: OutputBlock,
    BlockKind.TIME_RANGE: TimeRangeBlock,
    BlockKind.SLIDER: SliderBlock,
    BlockKind.NUMBER: NumberBlock,
    BlockKind.CHOICE: ChoiceBlock,
    BlockKind.TEXT: TextBlock,
    BlockKind.CHECK: CheckBlock,
    BlockKind.FILE: FileBlock,
    BlockKind.TOOL: ToolBlock,
    BlockKind.COMMAND: CommandBlock,
    BlockKind.PYTHON: PythonBlock,
    BlockKind.PREVIEW: PreviewBlock,
    BlockKind.BUTTONS: ButtonsBlock,
    BlockKind.NOTE: NoteBlock,
    BlockKind.LOG: LogBlock,
}
