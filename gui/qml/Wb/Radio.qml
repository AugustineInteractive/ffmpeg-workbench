import QtQuick
import QtQuick.Controls.Basic as B
import WbCore

// One choice of several, bound to a Var:  Radio { text: ...; variable: v; value: "fast" }
B.RadioButton {
    id: root
    property var variable: null
    property var value: text
    checked: variable ? variable.value === value : false
    onToggled: if (variable && checked) variable.value = value
    font.pixelSize: Ui.text
    hoverEnabled: true
    spacing: Ui.s2
    padding: 2
    indicator: Rectangle {
        implicitWidth: 18
        implicitHeight: 18
        x: root.mirrored ? root.width - width - root.leftPadding : root.leftPadding
        y: (root.height - height) / 2
        radius: 9
        color: Skin.c.field
        border.width: root.visualFocus ? 2 : 1
        border.color: root.checked || root.visualFocus ? Skin.c.accent : Skin.c.lineStrong
        opacity: root.enabled ? 1 : 0.5
        Rectangle {
            anchors.centerIn: parent
            width: 8; height: 8; radius: 4
            color: Skin.c.accent
            visible: root.checked
        }
    }
    contentItem: Text {
        text: root.text
        font: root.font
        color: root.enabled ? Skin.c.text : Skin.c.textDim
        wrapMode: Text.Wrap
        verticalAlignment: Text.AlignVCenter
        leftPadding: root.mirrored ? 0 : root.indicator.width + root.spacing
        rightPadding: root.mirrored ? root.indicator.width + root.spacing : 0
    }
}
