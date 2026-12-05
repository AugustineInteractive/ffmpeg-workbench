"""Settings: the page itself - made from its parts."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from core.i18n import (
    LANGUAGE_NAMES,
    SUPPORTED_LANGUAGES,
    get_language,
    set_language,
    t,
    t_or,
)
from core.scaling import px
from core.settings import load_settings
from tabs.base_tab import CLR, UI_FONT, BaseTab, make_header
from tabs.kit.hotkeys_panel import HotkeysPanel
from tabs.kit.privacy_panel import PrivacyPanel
from tabs.kit.settings_panels import BehaviourPanel, StoragePanel
from tabs.kit.tktyped import show_tab
from tabs.system.settings.appearance import SkinsPage
from tabs.system.settings.network import NetworkPage
from tabs.system.settings.system import DevPage, SystemPage
from tabs.system.settings.tools import DefaultsPage, ToolsPage


class SettingsTab(BaseTab):
    """The Settings page: every part together, plus what the app asks of a page."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.settings = load_settings()
        self._build_ui()

    def _build_ui(self) -> None:
        make_header(self, t("tab.settings"), icon="⚙")

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=px(15), pady=px(10))

        self.notebook = nb
        self.tools = ToolsPage(self, nb, self.settings)
        self.defaults = DefaultsPage(
            self, nb, self.settings, lambda: self.tools.ffmpeg_path_var.get()
        )
        self.behaviour = BehaviourPanel(nb, self.form_row)
        nb.add(self.behaviour, text=t_or("settings.tab_behaviour", "Behaviour"))
        self.hotkeys = HotkeysPanel(nb)
        nb.add(self.hotkeys, text=t_or("settings.tab_hotkeys", "Hotkeys"))
        self.network = NetworkPage(self, nb)
        self.skins = SkinsPage(self, nb)
        self._build_language_tab(nb)
        self.storage = StoragePanel(nb)
        nb.add(self.storage, text=t_or("settings.tab_storage", "Storage"))
        self.privacy = PrivacyPanel(nb)
        nb.add(self.privacy, text=t("settings.tab_privacy"))
        self.system = SystemPage(self, nb)
        self.dev = DevPage(self, nb)

    def show_system_info(self) -> None:
        """Help > System info: the System tab, its facts filled in."""
        self.system.show_system_info()

    def show_hotkeys(self) -> None:
        """Ctrl+Shift+K: straight to the Hotkeys page."""
        show_tab(self.notebook, str(self.hotkeys))

    # ─── Language ─────────────────────────────────────────────────────────────
    def _build_language_tab(self, nb: ttk.Notebook) -> None:
        f = ttk.Frame(nb)
        nb.add(f, text=t("advanced_settings.language"))

        tk.Label(
            f, text=t("advanced_settings.language_langue_idioma"), font=(UI_FONT, 12, "bold")
        ).pack(pady=px(20, 4))
        tk.Label(f, text=t("lang.subtitle"), font=(UI_FONT, 9), fg=CLR["fgdim"]).pack(
            pady=px(0, 18)
        )

        info_f = tk.Frame(f)
        info_f.pack(anchor="center")

        # Current language row
        row1 = tk.Frame(info_f)
        row1.pack(anchor="w", pady=px(4))
        tk.Label(row1, text=t("lang.current"), font=(UI_FONT, 10)).pack(side="left", padx=px(0, 8))
        cur_code = get_language()
        cur_name = LANGUAGE_NAMES.get(cur_code, cur_code)
        tk.Label(row1, text=cur_name, font=(UI_FONT, 10, "bold"), fg=CLR["accent"]).pack(
            side="left"
        )

        # Select language row
        row2 = tk.Frame(info_f)
        row2.pack(anchor="w", pady=px(12, 4))
        tk.Label(row2, text=t("advanced_settings.select_language"), font=(UI_FONT, 10)).pack(
            side="left", padx=px(0, 8)
        )

        display_names = [LANGUAGE_NAMES.get(c, c) for c in SUPPORTED_LANGUAGES]
        self._lang_var = tk.StringVar(value=LANGUAGE_NAMES.get(cur_code, cur_code))
        lang_cb = ttk.Combobox(
            row2,
            textvariable=self._lang_var,
            values=display_names,
            state="readonly",
            width=28,
            font=(UI_FONT, 10),
        )
        lang_cb.pack(side="left")

        # Save button
        def _save_language() -> None:
            chosen_name = self._lang_var.get()
            # Reverse look up: name → code
            code = next(
                (c for c in SUPPORTED_LANGUAGES if LANGUAGE_NAMES.get(c) == chosen_name), None
            )
            if not code:
                return
            set_language(code)
            msg_lbl.config(
                text=t("advanced_settings.language_saved_please_restart_the_app_to_apply_t"),
                fg=CLR["green"],
            )

        tk.Button(
            info_f,
            text=t("advanced_settings.save_language"),
            bg=CLR["accent"],
            fg="white",
            font=(UI_FONT, 10),
            padx=px(14),
            pady=px(4),
            relief="flat",
            cursor="hand2",
            command=_save_language,
        ).pack(pady=px(14))

        msg_lbl = tk.Label(
            info_f,
            text="",
            font=(UI_FONT, 9),
            fg=CLR["green"],
            wraplength=px(400),
            justify="center",
        )
        msg_lbl.pack()
