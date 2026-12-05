"""Settings.

Every preference in one place, on tabs: FFmpeg, Defaults, Network, Skins,
Language, System Info and Developer.  All settings I/O is delegated to
core.settings - no duplicated load/save logic.

The page is built from parts, one file each, each class adding to the one
before it: state (what the parts share) -> tools -> privacy -> network ->
appearance -> system -> tab (the page itself).
"""

from tabs.system.settings.tab import SettingsTab

__all__ = ["SettingsTab"]
