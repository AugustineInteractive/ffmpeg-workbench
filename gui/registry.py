"""gui/registry.py - which page each tool opens: its Python class and its QML.

A tool's module is imported the first time its page is opened (start-up stays
quick, and one broken tool can't stop the app: the window shows an error page
for it instead)."""

from __future__ import annotations

import importlib
import os
from dataclasses import dataclass
from typing import Any

from core.tools import ToolId

QML = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pages")


@dataclass(frozen=True)
class PageSpec:
    module: str  # gui.pages.<section>.<tool>
    cls: str  # its Page class
    qml: str  # its QML, under gui/pages

    def load(self) -> type[Any]:
        return getattr(importlib.import_module(self.module), self.cls)

    @property
    def qml_path(self) -> str:
        return os.path.join(QML, self.qml)


def _p(module: str, cls: str, qml: str) -> PageSpec:
    return PageSpec("gui.pages." + module, cls, qml)


PAGES: dict[ToolId, PageSpec] = {
    ToolId.AUDIO_REPLACER: _p("audio.replacer", "AudioReplacerPage", "audio/Replacer.qml"),
    ToolId.SHARPEN: _p("visuals.sharpen", "SharpenPage", "visuals/Sharpen.qml"),
    ToolId.BASIC_COLOUR_CORRECTOR: _p(
        "visuals.color_correct", "ColourCorrectorPage", "visuals/ColorCorrect.qml"
    ),
    ToolId.COLOUR_MATCH: _p("visuals.color_match", "ColourMatchPage", "visuals/ColorMatch.qml"),
    ToolId.DESHAKER: _p("visuals.deshaker", "DeshakerPage", "visuals/Deshaker.qml"),
    ToolId.MEDIA_GENERATOR: _p("visuals.media_gen", "MediaGeneratorPage", "visuals/MediaGen.qml"),
    ToolId.VIDEO_SCOPES: _p("visuals.scopes", "VideoScopesPage", "visuals/Scopes.qml"),
    ToolId.SPEED_RAMPER: _p("visuals.speed_ramp", "SpeedRamperPage", "visuals/SpeedRamp.qml"),
    ToolId.ANIMATED_ZOOM: _p("visuals.zoom", "AnimatedZoomPage", "visuals/Zoom.qml"),
    ToolId.TRANSITION_STUDIO: _p(
        "visuals.transitions", "TransitionStudioPage", "visuals/Transitions.qml"
    ),
    ToolId.SPECIAL_EFFECTS: _p("visuals.effects", "SpecialEffectsPage", "visuals/Effects.qml"),
    ToolId.LUT_APPLICATOR: _p("visuals.lut", "LUTApplicatorPage", "visuals/Lut.qml"),
}


def spec_of(tool: ToolId) -> PageSpec | None:
    return PAGES.get(tool)
