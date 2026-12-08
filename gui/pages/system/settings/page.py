"""Settings: the page itself - made from its parts, one per section, and which
section is on show (QML: ``page.section``)."""

from __future__ import annotations

from typing import ClassVar

from PySide6.QtCore import Property, Signal, Slot

from core.i18n import LANGUAGE_NAMES, SUPPORTED_LANGUAGES, get_language, set_language, t
from core.settings import load_settings
from core.skins import COLOUR_KEYS
from core.tools import ToolId
from gui.kit.page import Page
from gui.kit.var import StringVar
from gui.pages.system.settings.appearance import SkinsPart
from gui.pages.system.settings.behaviour import BehaviourPart
from gui.pages.system.settings.ffmpeg import DefaultsPart, FfmpegPart
from gui.pages.system.settings.hotkeys import HotkeysPart
from gui.pages.system.settings.network import NetworkPart
from gui.pages.system.settings.part import Part
from gui.pages.system.settings.privacy import PrivacyPart
from gui.pages.system.settings.storage import StoragePart
from gui.pages.system.settings.system import DevPart, SystemPart

#: the sections, in the order the list shows them: (key, the part's attribute)
SECTIONS: tuple[tuple[str, str], ...] = (
    ("appearance", "skins"),
    ("language", ""),
    ("behaviour", "behaviour"),
    ("defaults", "defaults"),
    ("hotkeys", "hotkeys"),
    ("network", "network"),
    ("privacy", "privacy"),
    ("storage", "storage"),
    ("ffmpeg", "tools"),
    ("system", "system"),
    ("developer", "dev"),
)


class SettingsPage(Page):
    """Every preference, a section at a time."""

    TOOL = ToolId.SETTINGS
    accepted_kinds: ClassVar[tuple[str, ...]] = ()
    #: the custom theme's colours were kept as ``_vars`` in 1.4 (a name the Qt kit
    #: keeps for itself)
    RECIPE_KEYS: ClassVar[dict[str, str]] = {
        f"skins.custom._colour_vars[{k}]": f"skins.custom._vars[{k}]" for k in COLOUR_KEYS
    }

    sectionChanged = Signal()
    languageChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.settings = load_settings()
        self.tools = FfmpegPart(self.settings)
        self.defaults = DefaultsPart(self.settings, self.tools.ffmpeg_path_var.get)
        self.behaviour = BehaviourPart()
        self.hotkeys = HotkeysPart()
        self.network = NetworkPart()
        self.skins = SkinsPart()
        code = get_language()
        self._lang_var = StringVar(LANGUAGE_NAMES.get(code, code))
        self._lang_note = ""
        self.storage = StoragePart()
        self.privacy = PrivacyPart()
        self.system = SystemPart()
        self.dev = DevPart()
        self._section = SECTIONS[0][0]

    # ── the section on show ─────────────────────────────────────────────────
    def _g_section(self) -> str:
        return self._section

    def _s_section(self, key: str) -> None:
        self.show_section(key)

    section = Property(str, _g_section, _s_section, notify=sectionChanged)  # type: ignore[assignment]

    def part(self, key: str) -> Part | None:
        attr = dict(SECTIONS).get(key, "")
        found = getattr(self, attr, None) if attr else None
        return found if isinstance(found, Part) else None

    def show_section(self, key: str) -> None:
        if key not in dict(SECTIONS):
            return
        if key != self._section:
            self._section = key
            self.sectionChanged.emit()
        part = self.part(key)
        if part is not None:
            part.on_show()

    def on_show(self) -> None:
        self.show_section(self._section)

    def show_system_info(self) -> None:
        """Help > System info: the System section, its facts filled in."""
        self.show_section("system")

    def show_hotkeys(self) -> None:
        """Ctrl+Shift+K: straight to the Hotkeys section."""
        self.show_section("hotkeys")

    # ── the language ────────────────────────────────────────────────────────
    def _g_languages(self) -> list[str]:
        return [LANGUAGE_NAMES.get(c, c) for c in SUPPORTED_LANGUAGES]

    def _g_lang_note(self) -> str:
        return self._lang_note

    languages = Property("QVariantList", _g_languages, constant=True)  # type: ignore[assignment]
    languageNote = Property(str, _g_lang_note, notify=languageChanged)  # type: ignore[assignment]

    @Slot(str, result=str)
    def languageCode(self, name: str) -> str:
        """The code of the language shown as *name* ("" if none)."""
        return next((c for c in SUPPORTED_LANGUAGES if LANGUAGE_NAMES.get(c) == name), "")

    @Slot(str, result=bool)
    def chooseLanguage(self, name: str) -> bool:
        """Keep the language shown as *name*: it applies when the app starts again
        (a page's choices keep their text in the language they were made in)."""
        code = self.languageCode(name)
        if not code:
            return False
        self._lang_var.set(name)
        if code != get_language():
            set_language(code)
        self._lang_note = t("advanced_settings.language_saved_please_restart_the_app_to_apply_t")
        self.languageChanged.emit()
        return True
