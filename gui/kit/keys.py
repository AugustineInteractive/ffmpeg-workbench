"""gui/kit/keys.py - a key press in Qt as core/hotkeys.py names keys
("Ctrl+Shift+S", "F5", "Num 1", "PageUp"): what Settings > Hotkeys records, the
same text the Tk window recorded for the same press."""

from __future__ import annotations

from PySide6.QtCore import Qt

from core import hotkeys as hk

K = Qt.Key
M = Qt.KeyboardModifier

#: keys with a name of their own (the rest of the printable ones are their character)
_NAMED: dict[int, str] = {
    K.Key_Space.value: "Space",
    K.Key_Return.value: "Enter",
    K.Key_Enter.value: "Enter",
    K.Key_Escape.value: "Esc",
    K.Key_Backspace.value: "Backspace",
    K.Key_Tab.value: "Tab",
    K.Key_Backtab.value: "Tab",
    K.Key_PageUp.value: "PageUp",
    K.Key_PageDown.value: "PageDown",
    K.Key_Delete.value: "Delete",
    K.Key_Insert.value: "Insert",
    K.Key_Home.value: "Home",
    K.Key_End.value: "End",
    K.Key_Left.value: "Left",
    K.Key_Right.value: "Right",
    K.Key_Up.value: "Up",
    K.Key_Down.value: "Down",
    K.Key_Pause.value: "Pause",
    K.Key_Print.value: "PrintScreen",
    K.Key_Menu.value: "Menu",
}
#: Shift, Ctrl and the like: not a key on their own
_MODIFIERS: frozenset[int] = frozenset(
    k.value
    for k in (
        K.Key_Shift,
        K.Key_Control,
        K.Key_Alt,
        K.Key_AltGr,
        K.Key_Meta,
        K.Key_Super_L,
        K.Key_Super_R,
        K.Key_Hyper_L,
        K.Key_Hyper_R,
        K.Key_CapsLock,
        K.Key_NumLock,
        K.Key_ScrollLock,
        K.Key_Mode_switch,
    )
)
#: the number pad's own keys, as Tk named them (KP_Add -> "Num Add")
_PAD: dict[str, str] = {"+": "Add", "-": "Subtract", "*": "Multiply", "/": "Divide", ".": "Decimal"}


def _name(key: int, keypad: bool) -> str:
    if key in _MODIFIERS:
        return ""
    if K.Key_F1.value <= key <= K.Key_F35.value:
        return f"F{key - K.Key_F1.value + 1}"
    named = _NAMED.get(key)
    if named is None and 0x21 <= key <= 0x7E:
        named = chr(key).upper()
    if named is None:
        return ""
    if keypad:
        return "Num " + _PAD.get(named, named)
    return named


def key_text(key: int, modifiers: int) -> str:
    """A press (Qt's key code and modifiers) as text; "" for a modifier on its own."""
    mods = M(modifiers)
    name = _name(key, bool(mods & M.KeypadModifier))
    shift = bool(mods & M.ShiftModifier) or key == K.Key_Backtab.value
    return hk.compose(
        name, ctrl=bool(mods & M.ControlModifier), alt=bool(mods & M.AltModifier), shift=shift
    )
