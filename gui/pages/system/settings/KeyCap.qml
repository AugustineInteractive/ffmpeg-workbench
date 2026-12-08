import QtQuick
import WbCore
import Wb

// A key as a keyboard shows it ("Ctrl+S"), or nothing.
Item {
    id: root
    property string text: ""
    implicitHeight: 22
    implicitWidth: 140
    Rectangle {
        visible: root.text !== ""
        width: Math.min(root.width, label.implicitWidth + 14)
        height: 22
        radius: 5
        color: Skin.c.raised
        border.color: Skin.c.lineStrong
        anchors.verticalCenter: parent.verticalCenter
        Text {
            id: label
            anchors.centerIn: parent
            text: root.text
            color: Skin.c.text
            font.family: Ui.mono
            font.pixelSize: Ui.textSmall
            elide: Text.ElideRight
            width: Math.min(implicitWidth, root.width - 14)
        }
    }
}
