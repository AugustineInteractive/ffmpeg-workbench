"""Settings › Behaviour, "Decode video with": Automatic, the processor, and each
way of decoding on the graphics card found on this computer (learned in the
background); the choice is saved at once and reaches every tool's commands."""

from __future__ import annotations

import tkinter as tk

import pytest

from core import capabilities, settings
from core.settings import VideoDecode
from tabs.kit.decode_choice import DECODE_LABELS, DecodeChoice

pytestmark = pytest.mark.gui


@pytest.fixture
def found_later(monkeypatch):
    """CUDA and Vulkan work, but that isn't known yet when the page is built."""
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


def _values(choice: DecodeChoice) -> list[str]:
    return list(choice.box.cget("values"))


def test_the_list_grows_once_the_card_is_known_and_a_pick_is_saved(ui, found_later):
    saved: list[VideoDecode] = []
    host = tk.Frame(ui.app)
    try:
        choice = DecodeChoice(host, saved.append)
        assert _values(choice) == [DECODE_LABELS[VideoDecode.AUTO], DECODE_LABELS[VideoDecode.CPU]]
        assert choice.box.get() == DECODE_LABELS[VideoDecode.AUTO]  # the default
        ui.wait_for(lambda: len(_values(choice)) == 4, timeout=30)
        assert _values(choice)[2:] == [
            DECODE_LABELS[VideoDecode.CUDA],
            DECODE_LABELS[VideoDecode.VULKAN],
        ]
        assert "NVIDIA" in choice.note.cget("text")
        choice.box.set(DECODE_LABELS[VideoDecode.VULKAN])
        choice.box.event_generate("<<ComboboxSelected>>")
        assert saved == [VideoDecode.VULKAN]
    finally:
        host.destroy()


def test_a_choice_not_found_any_more_is_still_shown(ui, monkeypatch):
    settings.HW_DECODE.set(VideoDecode.VAAPI)
    monkeypatch.setattr(capabilities, "peek", lambda name, default=None: [])
    host = tk.Frame(ui.app)
    try:
        choice = DecodeChoice(host, lambda _v: None)
        assert choice.box.get() == DECODE_LABELS[VideoDecode.VAAPI]
        assert DECODE_LABELS[VideoDecode.VAAPI] in _values(choice)
        assert "processor decodes" in choice.note.cget("text")
    finally:
        host.destroy()
        settings.HW_DECODE.set(VideoDecode.AUTO)


def test_the_settings_page_saves_the_processor_only(ui, found_later):
    page = ui.fresh("Settings")
    choice = _find(page.behaviour)
    choice.box.set(DECODE_LABELS[VideoDecode.CPU])
    choice.box.event_generate("<<ComboboxSelected>>")
    assert settings.HW_DECODE.get() is VideoDecode.CPU


def _find(widget: tk.Misc) -> DecodeChoice:
    if isinstance(widget, DecodeChoice):
        return widget
    for child in widget.winfo_children():
        with_choice = _find_or_none(child)
        if with_choice is not None:
            return with_choice
    raise AssertionError("no 'Decode video with' on the page")


def _find_or_none(widget: tk.Misc) -> DecodeChoice | None:
    try:
        return _find(widget)
    except AssertionError:
        return None
