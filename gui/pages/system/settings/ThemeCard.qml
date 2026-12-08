import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// One theme: a small window drawn in its colours, its name and what it's like.
Rectangle {
    id: root
    property var theme: ({})
    property bool chosen: false
    signal picked()
    readonly property var tc: theme.c || ({})
    implicitHeight: col.implicitHeight + Ui.s3 * 2
    implicitWidth: 190
    radius: Ui.radius
    color: area.containsMouse ? Skin.c.cardHover : Skin.c.raised
    border.width: chosen ? 2 : 1
    border.color: chosen ? Skin.c.accent : area.containsMouse ? Skin.c.lineStrong : Skin.c.line
    Behavior on border.color { ColorAnimation { duration: Ui.quick } }

    ColumnLayout {
        id: col
        anchors.fill: parent
        anchors.margins: Ui.s3
        spacing: Ui.s2
        // the miniature: sidebar, a title bar, a card and an accent button
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 84
            radius: 6
            clip: true
            color: root.tc.content || "#000000"
            border.color: Qt.rgba(0, 0, 0, 0.25)
            Rectangle {
                width: parent.width * 0.28; height: parent.height
                color: root.tc.sb_bg || "#000000"
                Column {
                    x: 6; y: 10; spacing: 6
                    Repeater {
                        model: 4
                        Rectangle {
                            required property int index
                            width: parent.parent.width - 12; height: 7; radius: 3
                            color: index === 1 ? root.tc.sb_hover || "#000000" : root.tc.sb_btn || "#FFFFFF"
                            opacity: index === 1 ? 1 : 0.45
                        }
                    }
                }
            }
            Rectangle {
                x: parent.width * 0.28 + 8; y: 8
                width: parent.width * 0.72 - 16; height: 30; radius: 4
                color: root.tc.panel || "#000000"
                Rectangle { x: 8; y: 8; width: parent.width * 0.55; height: 6; radius: 3; color: root.tc.fg || "#FFFFFF"; opacity: 0.85 }
                Rectangle { x: 8; y: 18; width: parent.width * 0.35; height: 5; radius: 2; color: root.tc.fgdim || "#888888" }
            }
            Rectangle {
                x: parent.width * 0.28 + 8; y: 48
                width: 52; height: 16; radius: 4
                color: root.tc.accent || "#3A8EE6"
            }
            Repeater {  // a theme with falling stars shows a few
                model: root.theme.stars ? [[0.4, 0.2], [0.7, 0.55], [0.9, 0.15], [0.55, 0.8], [0.18, 0.7]] : []
                Text {
                    required property var modelData
                    x: modelData[0] * parent.width; y: modelData[1] * parent.height
                    text: "✦"
                    color: root.tc.accent || "#FFFFFF"
                    font.pixelSize: 9
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Text {
                text: root.theme.title || ""
                color: Skin.c.text
                font.pixelSize: Ui.text
                font.weight: Font.DemiBold
                Layout.fillWidth: true
                elide: Text.ElideRight
            }
            Icon { name: "circle-check"; size: 17; color: Skin.c.accent; visible: root.chosen }
        }
        Hint {
            text: root.theme.blurb || ""
            Layout.fillWidth: true
            maximumLineCount: 3
            elide: Text.ElideRight
        }
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.picked()
    }
    activeFocusOnTab: true
    Keys.onReturnPressed: picked()
    Keys.onSpacePressed: picked()
    Accessible.role: Accessible.RadioButton
    Accessible.name: theme.title || ""
    Accessible.checked: chosen
}
