import QtQuick
import QtQuick.Controls.Basic as B
import WbCore

// A line of text bound to a Var:  Field { variable: page.vars.offset_var }
B.TextField {
    id: root
    property var variable: null
    property bool mono: false
    text: variable ? String(variable.value) : ""
    onTextEdited: if (variable) variable.value = text
    implicitHeight: Ui.control
    implicitWidth: 200
    leftPadding: Ui.s3
    rightPadding: Ui.s3
    color: Skin.c.fieldText
    placeholderTextColor: Skin.c.textDim
    selectionColor: Skin.c.accent
    selectedTextColor: Skin.c.textOnAccent
    font.pixelSize: Ui.text
    font.family: mono ? Ui.mono : font.family
    verticalAlignment: TextInput.AlignVCenter
    selectByMouse: true
    background: Rectangle {
        radius: Ui.radiusSmall
        color: Skin.c.field
        border.width: root.activeFocus ? 2 : 1
        border.color: root.activeFocus ? Skin.c.focus : (root.hovered ? Skin.c.lineStrong : Skin.c.line)
        opacity: root.enabled ? 1 : 0.5
        Behavior on border.color { ColorAnimation { duration: Ui.quick } }
    }
}
