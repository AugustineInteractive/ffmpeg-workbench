import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// A moment of the video, held in a DoubleVar: a slider and the time beside it.
// , and . step a frame (Shift: a second).  Anything more goes after it.
//   ScrubBar { variable: page.vars.pos_var; length: page.length; rate: 25 }
RowLayout {
    id: root
    property var variable: null
    property real length: 0
    property real rate: 25
    default property alias extra: more.data
    Layout.fillWidth: true
    spacing: Ui.s2
    function go(t) { if (root.variable) root.variable.value = Math.max(0, Math.min(root.length, t)) }
    B.Slider {
        id: pos
        Layout.fillWidth: true
        from: 0
        to: Math.max(0.01, root.length)
        value: root.variable ? Number(root.variable.value) : 0
        enabled: root.length > 0
        onMoved: root.go(value)
        Keys.onPressed: function(e) {
            var n = (e.modifiers & Qt.ShiftModifier) ? Math.round(root.rate) : 1
            if (e.key === Qt.Key_Period || e.key === Qt.Key_Greater) { root.go(value + n / root.rate); e.accepted = true }
            else if (e.key === Qt.Key_Comma || e.key === Qt.Key_Less) { root.go(value - n / root.rate); e.accepted = true }
        }
        background: Rectangle {
            x: pos.leftPadding; y: pos.topPadding + pos.availableHeight / 2 - 2
            width: pos.availableWidth; height: 4; radius: 2; color: Skin.c.line
            Rectangle { width: pos.visualPosition * parent.width; height: 4; radius: 2; color: Skin.c.accent }
        }
        handle: Rectangle {
            x: pos.leftPadding + pos.visualPosition * (pos.availableWidth - width)
            y: pos.topPadding + pos.availableHeight / 2 - 7
            width: 14; height: 14; radius: 7; color: Skin.c.text
            border.width: pos.visualFocus ? 2 : 0; border.color: Skin.c.focus
        }
    }
    Text {
        text: Tools.clock(root.variable ? Number(root.variable.value) : 0)
        color: Skin.c.textDim
        font.family: Ui.mono
        font.pixelSize: Ui.textSmall
    }
    RowLayout { id: more; spacing: Ui.s2 }
}
