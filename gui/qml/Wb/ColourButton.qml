import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Dialogs
import WbCore

// A colour to pick (gui.kit.widgets.ColourBox): a swatch, the system's colour
// chooser when clicked.
B.Button {
    id: root
    property var colour: null
    property bool showHex: true
    implicitHeight: Ui.control
    implicitWidth: showHex ? 120 : Ui.control + 10
    hoverEnabled: true
    onClicked: dialog.open()
    contentItem: Row {
        spacing: Ui.s2
        Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            width: 22; height: 22; radius: 5
            color: root.colour ? root.colour.value : "#FFFFFF"
            border.color: Skin.c.lineStrong
        }
        Text {
            visible: root.showHex
            anchors.verticalCenter: parent.verticalCenter
            text: root.colour ? root.colour.value : ""
            color: Skin.c.text
            font.family: Ui.mono
            font.pixelSize: Ui.textSmall
        }
    }
    background: Rectangle {
        radius: Ui.radiusSmall
        color: root.hovered ? Skin.c.cardHover : Skin.c.field
        border.width: root.visualFocus ? 2 : 1
        border.color: root.visualFocus ? Skin.c.focus : Skin.c.line
    }
    ColorDialog {
        id: dialog
        selectedColor: root.colour ? root.colour.value : "#FFFFFF"
        onAccepted: root.colour.pick(String(selectedColor).toUpperCase().slice(0, 7))
    }
}
