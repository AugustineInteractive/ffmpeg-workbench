import QtQuick
import QtQuick.Controls.Basic as B
import WbCore
import Wb

// Several lines of text bound to a Var (a command, a template).
//   TextBox { variable: page.vars.cmd_text; lines: 7 }
Rectangle {
    id: root
    property var variable: null
    property int lines: 6
    property bool mono: true
    property alias area: ta
    implicitHeight: lines * 20 + 16
    implicitWidth: 400
    radius: Ui.radiusSmall
    color: Skin.c.field
    border.width: ta.activeFocus ? 2 : 1
    border.color: ta.activeFocus ? Skin.c.focus : Skin.c.line
    function insert(text) {
        ta.insert(ta.cursorPosition, text)
        if (root.variable) root.variable.value = ta.text
    }
    B.ScrollView {
        anchors.fill: parent
        anchors.margins: 1
        B.TextArea {
            id: ta
            text: root.variable ? String(root.variable.value) : ""
            onTextChanged: if (root.variable && activeFocus && root.variable.value !== text) root.variable.value = text
            color: Skin.c.fieldText
            font.family: root.mono ? Ui.mono : font.family
            font.pixelSize: Ui.text
            wrapMode: TextEdit.Wrap
            selectByMouse: true
            selectionColor: Skin.c.accent
            selectedTextColor: Skin.c.textOnAccent
            padding: Ui.s2
            background: null
        }
    }
}
