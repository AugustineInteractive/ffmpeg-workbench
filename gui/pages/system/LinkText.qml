import QtQuick
import WbCore
import Wb

// Words that take you somewhere ("Browse all the tools on Home ›").
Text {
    id: root
    signal activated()
    color: Skin.c.accent
    font.pixelSize: Ui.text
    font.weight: Font.DemiBold
    font.underline: area.containsMouse || activeFocus
    activeFocusOnTab: true
    Keys.onReturnPressed: activated()
    Keys.onSpacePressed: activated()
    Accessible.role: Accessible.Link
    Accessible.name: text
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.activated()
    }
}
