import QtQuick
import QtQuick.Controls.Basic as B
import WbCore
import Wb

// Several lines of text (a command, code, a note) bound to a StringVar, or
// given as *text* with *edited(text)* when it loses focus.
Rectangle {
    id: root
    property var variable: null
    property string text: variable ? String(variable.value) : ""
    property bool mono: true
    property int lines: 4
    signal edited(string text)
    implicitHeight: Math.max(lines * 18 + 16, Math.min(320, area.implicitHeight + 4))
    implicitWidth: 400
    radius: Ui.radiusSmall
    color: Skin.c.field
    border.width: area.activeFocus ? 2 : 1
    border.color: area.activeFocus ? Skin.c.focus : Skin.c.line
    opacity: enabled ? 1 : 0.5
    B.ScrollView {
        anchors.fill: parent
        anchors.margins: 1
        B.TextArea {
            id: area
            text: root.text
            color: Skin.c.fieldText
            selectionColor: Skin.c.accent
            selectedTextColor: Skin.c.textOnAccent
            font.family: root.mono ? Ui.mono : font.family
            font.pixelSize: root.mono ? Ui.textSmall + 1 : Ui.text
            wrapMode: root.mono ? TextEdit.WrapAnywhere : TextEdit.Wrap
            selectByMouse: true
            padding: Ui.s2
            background: null
            onTextChanged: if (root.variable && text !== String(root.variable.value)) root.variable.value = text
            onActiveFocusChanged: if (!activeFocus) root.edited(text)
        }
    }
}
