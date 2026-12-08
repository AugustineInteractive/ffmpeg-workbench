import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// A heading over a group of cards, with its icon.
RowLayout {
    id: root
    property string icon: ""
    property alias text: label.text
    property color colour: Skin.c.text
    Layout.fillWidth: true
    spacing: Ui.s2
    Icon { name: root.icon; size: 18; color: Skin.c.accent; visible: root.icon !== "" }
    Text {
        id: label
        color: root.colour
        font.pixelSize: Ui.textLarge + 2
        font.weight: Font.Bold
        wrapMode: Text.Wrap
        Layout.fillWidth: true
    }
}
