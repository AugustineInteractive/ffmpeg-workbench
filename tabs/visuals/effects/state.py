"""Special Effects: what the page's parts share."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from tabs.base_tab import BaseTab


class EffectsState(BaseTab):
    """The widgets and settings more than one part of the page uses.

    Each is made by one part and read by others; declaring them here gives
    every part their types."""

    _sources: list[tk.StringVar]
    notebook: ttk.Notebook
