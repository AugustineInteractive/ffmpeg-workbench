import QtQuick
import QtQuick.Controls.Basic as B
import WbCore

// A tick box bound to a BooleanVar:  Check { text: qsTr("x.fade"); variable: page.vars.fade_var }
B.CheckBox {
    id: root
    property var variable: null
    checked: variable ? !!variable.value : false
    onToggled: if (variable) variable.value = checked
    font.pixelSize: Ui.text
    hoverEnabled: true
    spacing: Ui.s2
    padding: 2
    indicator: Rectangle {
        implicitWidth: 18
        implicitHeight: 18
        x: root.mirrored ? root.width - width - root.leftPadding : root.leftPadding
        y: (root.height - height) / 2
        radius: 5
        color: root.checked ? Skin.c.accent : Skin.c.field
        border.width: root.visualFocus ? 2 : 1
        border.color: root.visualFocus ? Skin.c.focus
                    : root.checked ? Skin.c.accent
                    : root.hovered ? Skin.c.lineStrong : Skin.c.lineStrong
        opacity: root.enabled ? 1 : 0.5
        Behavior on color { ColorAnimation { duration: Ui.quick } }
        Icon {
            anchors.centerIn: parent
            name: root.checked ? "check" : ""
            size: 13
            color: Skin.c.textOnAccent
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
