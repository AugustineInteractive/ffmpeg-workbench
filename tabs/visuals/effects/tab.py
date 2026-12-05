"""Special Effects: the page itself - made from its parts."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from core.i18n import t
from core.ops.fxlab import GROUPS as fl_groups
from core.scaling import px
from tabs.base_tab import make_header
from tabs.kit import dialogs
from tabs.kit.effect_lab import GROUP_TITLES, EffectLab
from tabs.visuals.effects.branding import BrandingPart
from tabs.widgets import surprise_button


class SpecialEffectsTab(BrandingPart):
    """
    Special Effects Studio - six categories of popular video effects,
    each in its own sub-tab.
    """

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self._sources = []  # every effect page's source video
        self._build_ui()

    def _build_ui(self) -> None:
        # ── Header ────────────────────────────────────────────────────────
        header = make_header(
            self, t("tab.special_effects"), t("effects.top_youtube_social_media_effects"), icon="✨"
        )
        surprise_button(header, self.surprise)

        # ── Category notebook ─────────────────────────────────────────────
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=px(12), pady=px(8))
        self.notebook = nb

        self._build_intros_tab(nb)
        self._build_outros_tab(nb)
        self._build_overlays_tab(nb)
        self._build_glitch_tab(nb)
        self._build_motion_tab(nb)
        self._build_branding_tab(nb)
        self.labs: dict[str, EffectLab] = {}
        for group in fl_groups:
            lab = EffectLab(nb, self, group)
            nb.add(lab, text=GROUP_TITLES[group])
            self.labs[group] = lab
            self._sources.append(lab.src_var)

    def hotkey_actions(self) -> dict[str, Callable[[], object]]:
        """This tool's own hotkeys (core/hotkeys.py; tabs/kit/contracts.py HasHotkeys)."""
        return {
            "play": lambda: self._lab_do(EffectLab.toggle_play),
            "next": lambda: self._lab_do(EffectLab.next_effect),
            "previous": lambda: self._lab_do(EffectLab.previous_effect),
        }

    def load_file(self, path: str) -> bool:
        """A dropped video becomes the source on every effect's page."""
        if dialogs.kind_of(path) != "video":
            return False
        for var in self._sources:
            var.set(path)
        return True
