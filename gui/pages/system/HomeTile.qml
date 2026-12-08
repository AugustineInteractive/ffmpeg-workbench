import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// One tool on Home: its icon, name and what it does, and a star for the favourites
// (or, for the last card of the Custom section, a new custom tab).
Card {
    id: root
    property var tool: ({})
    signal starred()
    readonly property bool isNew: !!tool.new
    implicitHeight: Math.max(64, words.implicitHeight + 22)
    color: isNew ? (hot ? Skin.c.accentSoft : "transparent") : (hot ? Skin.c.cardHover : Skin.c.card)
    border.color: isNew || hot ? Skin.c.accent : Skin.c.line
    Accessible.name: tool.title || ""
    RowLayout {
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: Ui.s3
        Rectangle {
            width: 34; height: 34; radius: 9
            color: root.isNew ? Skin.c.accentSoft : root.hot ? Skin.c.accentSoft : Skin.c.raised
            Behavior on color { ColorAnimation { duration: Ui.quick } }
            Icon { anchors.centerIn: parent; name: root.tool.icon || ""; size: 18; color: root.hot || root.isNew ? Skin.c.accent : Skin.c.text }
        }
        ColumnLayout {
            id: words
            Layout.fillWidth: true
            spacing: 0
            Text {
                text: root.tool.title || ""
                color: root.isNew ? Skin.c.accent : Skin.c.text
                font.pixelSize: Ui.text
                font.weight: Font.DemiBold
                wrapMode: Text.WrapAtWordBoundaryOrAnywhere  // a long name wraps, never cut short
                Layout.fillWidth: true
            }
            Text {
                text: root.tool.blurb || ""
                visible: text !== ""
                color: Skin.c.textDim
                font.pixelSize: Ui.textSmall
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }
        Item {
            visible: !root.isNew
            width: 30; height: 30
            Rectangle {
                anchors.fill: parent
                radius: 15
                color: star.containsMouse ? Skin.c.warnSoft : "transparent"
            }
            Icon {
                anchors.centerIn: parent
                name: "star"
                size: 17
                color: root.tool.favourite ? Skin.c.warn : Skin.c.textDim
                opacity: root.tool.favourite || root.hot || star.containsMouse ? 1 : 0.35
            }
            MouseArea {
                id: star
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: root.starred()
            }
            B.ToolTip.visible: star.containsMouse
            B.ToolTip.text: qsTr("home.star_tip")
            B.ToolTip.delay: 500
            z: 2
        }
    }
}
