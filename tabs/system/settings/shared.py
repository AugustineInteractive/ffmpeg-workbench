"""What every part of the Settings uses: helpers and constants."""

from __future__ import annotations

import tkinter as tk
from typing import Any

from core.i18n import (
    Labels,
    t,
    t_or,
)
from core.scaling import px
from core.settings import StartPage
from core.skins import (
    ColourKey,
)
from tabs.base_tab import CLR, UI_FONT


def custom_sections() -> list[tuple[str, list[tuple[str, ColourKey]]]]:
    """The custom skin's colours by section: (title, [(label, colour key), ...])."""
    return [
        (
            t_or("settings.sidebar", "Sidebar"),
            [
                (t("advanced_settings.sidebar_background"), "sb_bg"),
                (t("advanced_settings.category_header"), "sb_cat"),
                (t("advanced_settings.button_text_icons"), "sb_btn"),
                (t("advanced_settings.button_hover_background"), "sb_hover"),
                (t("advanced_settings.active_button_background"), "sb_active"),
            ],
        ),
        (
            t_or("settings.content_area", "Content Area"),
            [
                (t_or("settings.content_background", "Content background"), "content"),
                (t_or("settings.panel_card_background", "Panel / card background"), "panel"),
                (t_or("settings.primary_text", "Primary text"), "fg"),
                (t_or("settings.dimmed_secondary_text", "Dimmed / secondary text"), "fgdim"),
                (t_or("settings.border_color", "Border color"), "border"),
            ],
        ),
        (
            "Accent & Inputs",
            [
                (t_or("settings.accent_color", "Accent color"), "accent"),
                (t_or("settings.input_field_background", "Input field background"), "input_bg"),
                (t_or("settings.input_field_text", "Input field text"), "input_fg"),
            ],
        ),
        (
            t_or("settings.status_colors", "Status Colors"),
            [
                ("Success / green", "green"),
                ("Error / red", "red"),
                ("Warning / orange", "orange"),
                ("Highlight / pink", "pink"),
            ],
        ),
        (
            t_or("settings.console", "Console"),
            [
                (t_or("settings.console_background", "Console background"), "console_bg"),
                (t_or("settings.console_text", "Console text"), "console_fg"),
            ],
        ),
    ]


FormVar = tk.StringVar | tk.BooleanVar  # a network setting: text, or a tick box


def set_form(var: FormVar, value: object) -> None:
    """Put a setting's *value* in its form variable (a tick box takes a bool)."""
    if isinstance(var, tk.BooleanVar):
        var.set(bool(value))
    else:
        var.set(str(value))


#: the themes' names and descriptions, translated (core/skins.py keeps the English,
#: and the English name is what settings remember)
THEME_NAMES = Labels(
    "settings.theme",
    {
        "classic": "Classic",
        "space": "Space",
        "night": "Night",
        "dark_mode": "Dark Mode",
        "low_blue": "Low Blue",
        "mystical": "Mystical",
        "light": "Light",
        "high_contrast": "High Contrast",
        "custom": "Custom",
    },
)
THEME_BLURBS = Labels(
    "settings.theme_blurb",
    {
        "classic": "Professional dark. Premiere Pro inspired.",
        "space": "Deep space: dark navy with electric neon green.",
        "night": "Deep teal night mode. Easy on the eyes.",
        "dark_mode": "System dark mode. Matches macOS / Windows dark UI.",
        "low_blue": "Warm amber tones. Minimal blue light for late-night editing.",
        "mystical": "Fantasy purple with falling star particles ✨",
        "light": "Light and clear: dark text on white, for bright rooms and daylight.",
        "high_contrast": "White and yellow on black: the strongest contrast, for low vision.",
        "custom": "Your personal color scheme.",
    },
)

#: what each network situation means, translated (core/network.py keeps the English)
SITUATION_BLURBS = Labels(
    "settings.situation",
    {
        "auto": "Uses whatever Windows, macOS or your Linux desktop is set to: no proxy, a "
        "fixed proxy, or an automatic configuration script (common in companies and universities).",
        "direct": "Ignore any proxy settings on this computer.",
        "clash": "Local proxy app common in China and elsewhere.",
        "clash_verge": "Clash Verge's mixed port.",
        "v2rayn": "v2rayN's local HTTP port.",
        "v2raya": "v2rayA's local HTTP port.",
        "shadowsocks": "Shadowsocks clients' local SOCKS port.",
        "nekoray": "Mixed port of sing-box based apps.",
        "hiddify": "Hiddify's mixed port.",
        "privoxy": "Local filtering proxy.",
        "tor_browser": "Send everything through the Tor Browser's Tor; nothing goes out without "
        "it. Some sites block Tor.",
        "tor": "Send everything through a Tor service on this computer; nothing goes out without it.",
        "offline": "For air-gapped or metered machines: no downloads, no update checks.",
    },
)


def connection_rows() -> list[tuple[str, str, int]]:
    """Settings › Network's connection details: (label, setting, box width)."""
    return [
        (
            t_or(
                "settings.don_t_use_the_proxy_for_comma_separated",
                "Don't use the proxy for (comma-separated):",
            ),
            "network.no_proxy",
            40,
        ),
        (
            t_or(
                "settings.bandwidth_limit_for_downloads_e_g_2m_500k",
                "Bandwidth limit for downloads (e.g. 2M, 500K):",
            ),
            "network.bandwidth_limit",
            10,
        ),
        (
            t_or(
                "settings.send_from_this_local_address_choose_the_connecti",
                "Send from this local address (choose the connection):",
            ),
            "network.source_address",
            20,
        ),
        (
            t_or(
                "settings.run_downloads_through_this_command_vpn_split_tun",
                "Run downloads through this command (VPN split tunnelling):",
            ),
            "network.wrapper",
            30,
        ),
        (t_or("settings.timeout_seconds", "Timeout (seconds):"), "network.socket_timeout", 6),
        (
            t_or(
                "settings.browser_identity_user_agent_blank_default",
                "Browser identity (User-Agent), blank = default:",
            ),
            "network.user_agent",
            40,
        ),
    ]


def theme_code(name: str) -> str:
    return name.lower().replace(" ", "_")


class NetForm:
    """What every section of the Network tab builds with: the scrolling body,
    the saved settings, one Tk variable per setting (kept in *variables*)."""

    def __init__(self, body: tk.Frame, cfg: dict[str, Any], variables: dict[str, FormVar]) -> None:
        self.body, self.cfg, self.variables = body, cfg, variables

    def var(self, key: str) -> FormVar:
        from core import network as _net

        default = _net.DEFAULTS[key]
        v: FormVar = (
            tk.BooleanVar(value=bool(self.cfg.get(key, default)))
            if isinstance(default, bool)
            else tk.StringVar(value=str(self.cfg.get(key, default) or ""))
        )
        self.variables[key] = v
        return v

    def text_var(self, key: str) -> tk.StringVar:
        v = self.var(key)
        assert isinstance(v, tk.StringVar), key
        return v

    def section(self, title: str) -> tk.LabelFrame:
        lf = tk.LabelFrame(self.body, text=f"  {title}  ", padx=px(12), pady=px(8))
        lf.pack(fill="x", padx=px(20), pady=px(6))
        return lf

    def hint(self, parent: tk.Misc, text: str) -> None:
        tk.Label(
            parent,
            text=text,
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
            justify="left",
            anchor="w",
            wraplength=px(760),
        ).pack(anchor="w", fill="x")


START_CHOICES = Labels(
    "settings.start_choices",
    {
        StartPage.START: "Start - What do you want to do?",
        StartPage.HOME: "Home - all tools",
        StartPage.LAST: "The last tool I used",
    },
)
