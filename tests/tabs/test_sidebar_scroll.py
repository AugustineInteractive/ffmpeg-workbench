"""Opening a tool brings its row into view in the sidebar (not past it)."""

from __future__ import annotations

import pytest

from core.tools import ToolId


@pytest.mark.gui
@pytest.mark.parametrize(
    "tool", [ToolId.UNIVERSAL_DOWNSIZER, ToolId.METADATA_CLEANER, ToolId.SHARPEN]
)
def test_the_open_tool_is_in_view(ui, tool):
    ui.app.sidebar.scroll_top()
    ui.app.update()
    ui.open(tool)
    ui.pump(0.2)
    side = ui.app.sidebar
    btn = side.buttons[tool]
    top = side.canvas.winfo_rooty()
    y = btn.winfo_rooty()
    assert top <= y and y + btn.winfo_height() <= top + side.canvas.winfo_height(), tool
