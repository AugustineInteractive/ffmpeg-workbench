import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// One tool in the sidebar: its icon and name; the open one stands out.
Item {
    id: root
    property var entry: ({})
    property bool active: false
    property bool pinned: false
    signal clicked()
    signal menuAsked()
    height: pinned ? 38 : 32

    Rectangle {
        anchors.fill: parent
        anchors.leftMargin: Ui.s2
        anchors.rightMargin: Ui.s2
        radius: Ui.radiusSmall
        color: root.active ? Skin.c.accentSoft : area.containsMouse ? Skin.c.sidebarHover : "transparent"
        Behavior on color { ColorAnimation { duration: Ui.quick } }
        Rectangle {  // the open tool's marker
            visible: root.active
            width: 3; height: parent.height - 12; radius: 2
            anchors.verticalCenter: parent.verticalCenter
            anchors.left: parent.left
            color: Skin.c.accent
        }
    }
    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: Ui.s4 + 2
        anchors.rightMargin: Ui.s4
        spacing: Ui.s3
        Icon {
            name: root.entry.icon || ""
            size: root.pinned ? 17 : 16
            color: root.active ? Skin.c.accent : (area.containsMouse ? Skin.c.text : Skin.c.sidebarText)
        }
        Text {
            text: root.entry.title || ""
            color: root.active ? Skin.c.text : (area.containsMouse ? Skin.c.text : Skin.c.sidebarText)
            font.pixelSize: Ui.text
            font.weight: root.active || root.pinned ? Font.DemiBold : Font.Normal
            Layout.fillWidth: true
            elide: Text.ElideRight
        }
        Icon {
            name: "star"
            size: 13
            color: Skin.c.warn
            visible: !!root.entry.favourite && !root.pinned
            opacity: 0.8
        }
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
        onClicked: function(m) { if (m.button === Qt.RightButton) root.menuAsked(); else root.clicked() }
    }
    Accessible.role: Accessible.Button
    Accessible.name: root.entry.title || ""
}
