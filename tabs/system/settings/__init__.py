"""Settings.

Every preference in one place, on tabs: FFmpeg, Defaults, Network, Skins,
Language, System Info and Developer.  All settings I/O is delegated to
core.settings - no duplicated load/save logic.

The page (tab.py) holds a part for each tab of the notebook, each in its own
file and owning its settings: tools.py (FFmpeg, Defaults), network.py with
net_forms.py and privacy.py (Network), appearance.py (Skins), system.py
(System Info, Developer).
"""

from tabs.system.settings.tab import SettingsTab

__all__ = ["SettingsTab"]
