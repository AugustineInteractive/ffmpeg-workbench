import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// One recent tool or file: its icon and name.
Rectangle {
    id: root
    property string icon: ""
    property string text: ""
    property string tip: ""
    signal activated()
    implicitHeight: 32
    radius: Ui.radiusSmall
    color: area.containsMouse || activeFocus ? Skin.c.cardHover : "transparent"
    activeFocusOnTab: true
    Keys.onReturnPressed: activated()
    Keys.onSpacePressed: activated()
    Accessible.role: Accessible.Link
    Accessible.name: text
    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: Ui.s2
        anchors.rightMargin: Ui.s2
        spacing: Ui.s2
        Icon { name: root.icon; size: 16; color: Skin.c.accent }
        Text {
            text: root.text
            color: area.containsMouse ? Skin.c.accent : Skin.c.text
            font.pixelSize: Ui.text
            elide: Text.ElideMiddle
            Layout.fillWidth: true
        }
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.activated()
    }
    B.ToolTip.visible: tip !== "" && area.containsMouse
    B.ToolTip.text: tip
    B.ToolTip.delay: 600
}
