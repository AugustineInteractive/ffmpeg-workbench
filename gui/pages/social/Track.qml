import QtQuick
import QtQuick.Controls.Basic as B
import WbCore

// A plain slider in the app's look (the page decides what a move does).
B.Slider {
    id: s
    implicitHeight: 24
    hoverEnabled: true
    background: Rectangle {
        x: s.leftPadding; y: s.topPadding + s.availableHeight / 2 - 2
        width: s.availableWidth; height: 4; radius: 2; color: Skin.c.line
        Rectangle { width: s.visualPosition * parent.width; height: 4; radius: 2; color: s.enabled ? Skin.c.accent : Skin.c.textDim }
    }
    handle: Rectangle {
        x: s.leftPadding + s.visualPosition * (s.availableWidth - width)
        y: s.topPadding + s.availableHeight / 2 - 7
        width: 14; height: 14; radius: 7
        color: s.pressed ? Skin.c.accentPress : Skin.c.text
        border.width: s.visualFocus ? 3 : 0
        border.color: Skin.c.focus
    }
}
