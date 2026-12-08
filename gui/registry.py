"""gui/registry.py - which page each tool opens: its Python class and its QML.

A tool's module is imported the first time its page is opened (start-up stays
quick, and one broken tool can't stop the app: the window shows an error page
for it instead)."""

from __future__ import annotations

import importlib
import os
from dataclasses import dataclass
from typing import Any

from core import custom_tabs
from core.tools import ToolId, parse

QML = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pages")


@dataclass(frozen=True)
class PageSpec:
    module: str  # gui.pages.<section>.<tool>
    cls: str  # its Page class
    qml: str  # its QML, under gui/pages
    keyed: bool = False  # made with its key too (a custom tab: its id)

    def load(self) -> type[Any]:
        return getattr(importlib.import_module(self.module), self.cls)

    def make(self, shell: Any, key: str) -> Any:
        """The page, for *key* (a tool's id, "quick", a custom tab's id)."""
        cls = self.load()
        return cls(shell, key) if self.keyed else cls(shell)

    @property
    def qml_path(self) -> str:
        return os.path.join(QML, self.qml)


def _p(module: str, cls: str, qml: str) -> PageSpec:
    return PageSpec("gui.pages." + module, cls, qml)


PAGES: dict[ToolId, PageSpec] = {
    ToolId.AUDIO_REPLACER: _p("audio.replacer", "AudioReplacerPage", "audio/Replacer.qml"),
    ToolId.SHARPEN: _p("visuals.sharpen", "SharpenPage", "visuals/Sharpen.qml"),
    ToolId.ALL_IN_ONE_BUILDER: _p("builder.all_in_one", "AllInOnePage", "builder/AllInOne.qml"),
}

#: the Builder's own "Quick adjustments" step (core/step_catalog.py QUICK)
QUICK = _p("builder.quick", "QuickAdjustPage", "builder/Quick.qml")
#: every custom tab (``custom:...``): one page class, made with the tab's id
CUSTOM = PageSpec("gui.pages.custom.page", "CustomPage", "custom/CustomTab.qml", keyed=True)


def spec_of(tool: ToolId) -> PageSpec | None:
    return PAGES.get(tool)


def spec_for(key: str) -> PageSpec | None:
    """The page *key* opens: a tool's, a custom tab's, or the Builder's Quick
    adjustments ("quick"); None when it has no Qt page yet."""
    if custom_tabs.is_custom(key):
        return CUSTOM
    if key == "quick":
        return QUICK
    tool = parse(key)
    return PAGES.get(tool) if tool is not None else None
