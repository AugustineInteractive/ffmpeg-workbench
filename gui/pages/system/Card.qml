import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// A card to click (a goal, a tool): it lifts a little under the mouse or the
// keyboard, and Enter or Space opens it like a click.
Rectangle {
    id: root
    signal activated()
    property bool hot: area.containsMouse || activeFocus
    default property alias content: holder.data
    property int padding: Ui.s3
    implicitHeight: holder.implicitHeight + padding * 2
    radius: Ui.radius
    color: hot ? Skin.c.cardHover : Skin.c.card
    border.width: activeFocus ? 2 : 1
    border.color: hot ? Skin.c.accent : Skin.c.line
    activeFocusOnTab: true
    Behavior on color { ColorAnimation { duration: Ui.quick } }
    Behavior on border.color { ColorAnimation { duration: Ui.quick } }
    Keys.onReturnPressed: activated()
    Keys.onEnterPressed: activated()
    Keys.onSpacePressed: activated()
    Accessible.role: Accessible.Button
    ColumnLayout {
        id: holder
        anchors.fill: parent
        anchors.margins: root.padding
        spacing: 0
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.activated()
    }
}
