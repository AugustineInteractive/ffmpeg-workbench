import QtQuick
import WbCore

// A small label over a picture ("Before", "After").
Rectangle {
    id: root
    property alias text: label.text
    property bool accent: false
    width: label.implicitWidth + 14
    height: 22
    radius: 11
    color: accent ? Skin.c.accent : "#B0000000"
    Text {
        id: label
        anchors.centerIn: parent
        color: root.accent ? Skin.c.textOnAccent : "#F0F0F0"
        font.pixelSize: 11
        font.weight: Font.DemiBold
    }
}
