"""Settings on the Qt window: its sections, each change kept (and shown at once
where it shows), hotkeys changed and reset, the custom theme's colours, network
situations, storage measured, decoding choices that grow once known."""

from __future__ import annotations

import pytest

from core import capabilities, settings
from core import hotkeys as hk
from core.settings import StartPage, VideoDecode
from core.settings_labels import DECODE_LABELS

pytestmark = [pytest.mark.qt]


def _page(qt, section: str = "appearance"):
    page = qt.open("settings")
    page.show_section(section)
    qt.pump(0.2)
    return page


def test_every_section_shows(qt):
    page = _page(qt)
    expected = {
        "appearance": "Application Skins",
        "language": "Language / Langue / Idioma",
        "behaviour": "Jobs run at the same time",
        "defaults": "Start the app on",
        "hotkeys": "Change key…",
        "network": "How should the app connect?",
        "privacy": "Delete securely",
        "storage": "Measure again",
        "ffmpeg": "Custom FFmpeg Path",
        "system": "System & Hardware Information",
        "developer": "FFmpeg Command Runner",
    }
    for section, text in expected.items():
        page.show_section(section)
        qt.pump(0.15)
        assert page.section == section
        assert text in qt.texts("settings"), section
    page.show_section("appearance")


def test_help_menu_and_ctrl_shift_k_open_their_sections(qt):
    page = _page(qt)
    page.show_hotkeys()
    assert page.section == "hotkeys"
    page.show_system_info()
    assert page.section == "system"
    qt.wait_for(lambda: "OPERATING SYSTEM" in page.system.info, 60)


def test_the_start_page_choice_is_saved(qt):
    page = _page(qt, "defaults")
    page.defaults.start_box.value = StartPage.LAST
    assert page.defaults.save()
    assert settings.get("start_page") == "last"
    page.defaults.start_box.value = StartPage.START
    page.defaults.save()
    assert settings.get("start_page") == "start"


def test_a_missing_own_ffmpeg_is_refused(qt, tmp_path):
    page = _page(qt, "defaults")
    page.tools.ffmpeg_path_var.set(str(tmp_path / "nope"))
    try:
        assert not page.defaults.save()
        assert page.defaults.tone == "bad" and "nope" in page.defaults.status_text
    finally:
        page.tools.ffmpeg_path_var.set("")


# ── hotkeys ──────────────────────────────────────────────────────────────────


def test_the_hotkeys_page_changes_and_resets_keys(qt):
    page = _page(qt, "hotkeys")
    part = page.hotkeys
    try:
        qt.answer(0)  # Ctrl+O is taken: use it anyway
        assert part.setKey("global.quit", 0, "Ctrl+O")
        assert part.row("global.quit")["key"] == "Ctrl+O"
        assert part.row("global.open_file")["key"] == ""
        qt.answer(1)  # ...but not this time
        assert not part.setKey("global.open_file", 0, "Ctrl+O")
        part.search_var.set("quit")
        assert part.row("global.quit") and part.row("global.open_file") is None
        part.search_var.set("")
        part.chosen = "global.quit"
        part.clear()
        assert part.row("global.quit")["key"] == ""
        part.resetOne()
        assert part.row("global.quit")["key"] == "Ctrl+Q"
    finally:
        qt.answer(0)
        part.resetAll()
    assert part.row("global.open_file")["key"] == "Ctrl+O"
    assert hk.slot("global.quit", 0) == "Ctrl+Q"


def test_the_key_catcher_reads_a_press(qt):
    from PySide6.QtCore import Qt

    part = _page(qt, "hotkeys").hotkeys
    ctrl_shift = (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier).value
    assert part.keyName(Qt.Key.Key_K.value, ctrl_shift) == "Ctrl+Shift+K"
    assert part.keyName(Qt.Key.Key_Shift.value, Qt.KeyboardModifier.ShiftModifier.value) == ""
    assert part.keyName(Qt.Key.Key_F5.value, 0) == "F5"
    assert part.keyName(Qt.Key.Key_PageUp.value, 0) == "PageUp"
    assert part.keyName(Qt.Key.Key_1.value, Qt.KeyboardModifier.KeypadModifier.value) == "Num 1"
    shift = Qt.KeyboardModifier.ShiftModifier.value
    assert part.keyName(Qt.Key.Key_Exclam.value, shift) == "!"  # the character says Shift


# ── behaviour, decoding, storage ─────────────────────────────────────────────


def test_behaviour_saves_at_once_and_refuses_nonsense(qt):
    part = _page(qt, "behaviour").behaviour
    try:
        part.jobs_var.set("3")
        part.existing_var.set("rename")
        assert settings.MAX_PARALLEL_JOBS.get() == 3
        assert settings.OVERWRITE_POLICY.get() == "rename"
        part.existing_var.set("nonsense")
        assert settings.OVERWRITE_POLICY.get() == "rename" and part.tone == "bad"
        part.low_priority_var.set(not settings.LOW_PRIORITY_JOBS.get())
        assert settings.LOW_PRIORITY_JOBS.get() == part.low_priority_var.get()
        part.scale_var.set("1.5")
        assert settings.UI_SCALE.get() == "1.5" and "Restart" in part.status_text
    finally:
        settings.MAX_PARALLEL_JOBS.set(1)
        settings.OVERWRITE_POLICY.set("ask")
        settings.LOW_PRIORITY_JOBS.set(False)
        settings.UI_SCALE.set("auto")


@pytest.fixture
def found_later(monkeypatch):
    """CUDA and Vulkan work, but that isn't known yet when the page is made."""
    real_get, real_peek = capabilities.get, capabilities.peek
    monkeypatch.setattr(
        capabilities,
        "peek",
        lambda name, default=None: None if name == "hw_decode" else real_peek(name, default),
    )
    monkeypatch.setattr(
        capabilities,
        "get",
        lambda name: ["cuda", "vulkan"] if name == "hw_decode" else real_get(name),
    )
    yield
    settings.HW_DECODE.set(VideoDecode.AUTO)


def test_decoding_choices_grow_once_the_card_is_known(qt, found_later):
    from gui.pages.system.settings.behaviour import BehaviourPart

    part = BehaviourPart()
    texts = [c["text"] for c in part.decode_choices()]
    assert texts == [DECODE_LABELS[VideoDecode.AUTO], DECODE_LABELS[VideoDecode.CPU]]
    assert part.decode_var.get() == "auto"
    qt.wait_for(lambda: len(part.decode_choices()) == 4, timeout=30)
    assert [c["value"] for c in part.decode_choices()][2:] == ["cuda", "vulkan"]
    assert "NVIDIA" in part.decode_note()
    part.decode_var.set("vulkan")
    assert settings.HW_DECODE.get() is VideoDecode.VULKAN
    part.decode_var.set("cpu")
    assert settings.HW_DECODE.get() is VideoDecode.CPU


def test_a_decoding_choice_not_found_any_more_is_still_shown(qt, monkeypatch):
    from gui.pages.system.settings.behaviour import BehaviourPart

    settings.HW_DECODE.set(VideoDecode.VAAPI)
    monkeypatch.setattr(capabilities, "peek", lambda name, default=None: [])
    try:
        part = BehaviourPart()
        assert part.decode_var.get() == "vaapi"
        assert "vaapi" in [c["value"] for c in part.decode_choices()]
        assert "processor decodes" in part.decode_note()
    finally:
        settings.HW_DECODE.set(VideoDecode.AUTO)


def test_the_storage_section_measures(qt):
    from core import storage

    part = _page(qt, "storage").storage
    qt.wait_for(lambda: part.row("cache") is not None, 60)
    assert part.row("temp")["where"] == storage.temp_root()
    assert "In all" in part.status_text
    part.chosen = "logs"
    qt.answer(1)  # "Empty the logs?" - no
    part.emptyChosen()
    assert qt.messages("question")


# ── appearance ───────────────────────────────────────────────────────────────


def test_a_theme_chosen_shows_at_once(qt):
    page = _page(qt)
    skin = qt.window.skin
    try:
        page.skins.select("Light")
        skin.use("Light")  # what the card's click does in QML
        assert settings.THEME.get() == "Light" and skin.name == "Light"
        assert skin.c["light"]
        assert page.skins.vars["_skin_var"].get() == "Light"
    finally:
        skin.use("Classic")


def test_the_custom_colours_are_kept_and_reset(qt):
    from core.skins import CUSTOM_DEFAULTS, get_skin

    custom = _page(qt).skins.custom
    custom._colour_vars["accent"].set("#12ab9c")
    assert custom.typed("accent")
    assert get_skin("Custom")["accent"] == "#12AB9C"
    assert custom._boxes["accent"].colour == "#12AB9C"
    custom._colour_vars["accent"].set("not a colour")
    assert not custom.typed("accent")
    custom._boxes["panel"].pick("#334455")  # the swatch's colour chooser
    assert custom.colour("panel") == "#334455" and get_skin("Custom")["panel"] == "#334455"
    custom.resetDefaults()
    assert get_skin("Custom")["accent"] == CUSTOM_DEFAULTS["accent"]
    assert custom.colour("panel") == CUSTOM_DEFAULTS["panel"]


def test_the_stars_settings_are_kept_and_reach_the_window(qt):
    part = _page(qt).skins
    skin = qt.window.skin
    try:
        part._star_count_var.set(80)
        part._star_speed_var.set(2.5)
        assert settings.STAR_COUNT.get() == 80 and settings.STAR_SPEED.get() == 2.5
        skin.refreshStars()
        assert skin.starCount == 80 and skin.starSpeed == 2.5
        assert part.speedText == "Very fast"
    finally:
        part._star_count_var.set(55)
        part._star_speed_var.set(1.0)


def test_the_language_is_kept_for_the_next_start(qt):
    from core import i18n

    page = _page(qt, "language")
    try:
        assert page.languageCode("Deutsch") == "de_DE"
        assert page.chooseLanguage("Deutsch")
        assert settings.get("language") == "de_DE"
        assert page._lang_var.get() == "Deutsch"
        assert "neu" in page.languageNote  # said in the language chosen, as 1.4 did
        qt.pump(0.1)
        assert "Restart now" in qt.texts("settings")
        assert not page.chooseLanguage("Klingon")
    finally:
        page.chooseLanguage(i18n.LANGUAGE_NAMES["en_US"])
        i18n.set_language("en_US")


# ── privacy, network, developer ──────────────────────────────────────────────


def test_custom_python_needs_a_yes(qt):
    part = _page(qt, "privacy").privacy
    qt.answer(1)  # no
    part.python_var.set(True)
    assert not part.python_var.get() and not settings.CUSTOM_PYTHON.get()
    qt.answer(0)
    part.python_var.set(True)
    try:
        assert settings.CUSTOM_PYTHON.get()
    finally:
        part.python_var.set(False)
    assert not settings.CUSTOM_PYTHON.get()


def test_nothing_to_delete_securely_says_so(qt, tmp_path):
    part = _page(qt, "privacy").privacy
    qt.choose_file(str(tmp_path))
    part.chooseFolder()
    assert str(tmp_path) in part.target
    part.shredNow()
    assert part.status_text
    part.useLogs()


def test_a_network_situation_fills_the_form_until_saved(qt):
    from core import network as net

    part = _page(qt, "network").network
    v = part.netVars
    part.vars["_net_app_var"].set(part.appChoices[0])
    part.choose("app")
    assert part.vars["_net_situation_var"].get() == "app"  # not flipped to "custom"
    assert v["network.mode"].get() == "manual" and v["network.proxy_port"].get()
    assert net.mode() == "auto"  # nothing kept yet
    v["network.proxy_host"].set("10.0.0.2")  # typed by hand: your own proxy
    assert part.vars["_net_situation_var"].get() == "custom"
    qt.answer(0)
    part.resetAll()
    assert v["network.proxy_host"].get() == str(net.DEFAULTS["network.proxy_host"])
    assert part.vars["_net_situation_var"].get() == "auto"


@pytest.mark.ffmpeg
def test_the_developer_console_runs_a_command(qt):
    part = _page(qt, "developer").dev
    part.paste("version")
    assert "-version" in part.dev_cmd_var.get()
    part.run()
    qt.wait_for(lambda: "[Exited 0]" in part.dev_console.text, 60)
    assert "ffmpeg version" in part.dev_console.text
    part.clear()
    assert part.dev_console.text == ""


def test_a_key_pressed_in_the_catcher_is_given_to_the_action(qt):
    from PySide6.QtCore import Q_ARG, QMetaObject, QObject, Qt
    from PySide6.QtTest import QTest

    part = _page(qt, "hotkeys").hotkeys
    catcher = qt.root.findChild(QObject, "keyCatcher")
    assert catcher is not None
    qt.root.requestActivate()
    QMetaObject.invokeMethod(
        catcher, "ask", Q_ARG("QVariant", "global.full_screen"), Q_ARG("QVariant", 1)
    )
    qt.pump(0.2)
    try:
        QTest.keyClick(qt.root, Qt.Key.Key_F9, Qt.KeyboardModifier.ControlModifier)
        qt.pump(0.1)
        if catcher.property("key") == "":
            pytest.skip("this display gives the window no keyboard focus")
        assert catcher.property("key") == "Ctrl+F9"
        QMetaObject.invokeMethod(catcher, "finish", Q_ARG("QVariant", catcher.property("key")))
        qt.pump(0.1)
        assert hk.slot("global.full_screen", 1) == "Ctrl+F9"
        assert part.row("global.full_screen")["alt"] == "Ctrl+F9"
    finally:
        hk.reset("global.full_screen")
        part.fill()


def test_a_typed_command_keeps_windows_paths(monkeypatch):
    from gui.pages.system.settings import system

    monkeypatch.setattr(system.os, "name", "nt")
    assert system.split_command(r'"C:\Program Files\x\ffmpeg.exe" -i C:\v\in.mp4 -f null -') == [
        r"C:\Program Files\x\ffmpeg.exe", "-i", r"C:\v\in.mp4", "-f", "null", "-",
    ]  # fmt: skip
