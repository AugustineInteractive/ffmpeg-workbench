"""Settings: what the page's parts share."""

from __future__ import annotations

import tkinter as tk
from typing import Any

from tabs.base_tab import BaseTab


class SettingsState(BaseTab):
    """The widgets and settings more than one part of the page uses.

    Each is made by one part and read by others; declaring them here gives
    every part their types."""

    # made by the network section's builders (the app and Tor drop-downs)
    _net_app_var: tk.StringVar
    _net_tor_var: tk.StringVar
    settings: dict[str, Any]
