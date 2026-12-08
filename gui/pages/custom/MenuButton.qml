import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// A button opening a short list of actions under it.
//   MenuButton { items: [{ text, icon, enabled, run: function() {...} }] }
Button {
    id: root
    property var items: []
    iconName: "ellipsis"
    onClicked: pop.open()
    B.Popup {
        id: pop
        y: root.height + 4
        x: root.mirrored ? 0 : root.width - width
        padding: 4
        background: Rectangle { radius: Ui.radiusSmall; color: Skin.c.raised; border.color: Skin.c.lineStrong }
        contentItem: ColumnLayout {
            spacing: 0
            Repeater {
                model: root.items
                delegate: Rectangle {
                    id: item
                    required property var modelData
                    readonly property bool on: modelData.enabled !== false
                    Layout.fillWidth: true
                    Layout.minimumWidth: 240
                    implicitWidth: row.implicitWidth + Ui.s3 * 2
                    implicitHeight: 32
                    radius: Ui.radiusSmall - 2
                    color: hover.hovered && on ? Skin.c.accentSoft : "transparent"
                    opacity: on ? 1 : 0.5
                    HoverHandler { id: hover }
                    Row {
                        id: row
                        anchors.verticalCenter: parent.verticalCenter
                        x: Ui.s3
                        spacing: Ui.s2
                        Icon {
                            name: item.modelData.icon || ""
                            size: 15
                            color: item.modelData.danger ? Skin.c.bad : Skin.c.textDim
                            anchors.verticalCenter: parent.verticalCenter
                        }
                        Text {
                            text: item.modelData.text
                            color: item.modelData.danger ? Skin.c.bad : Skin.c.text
                            font.pixelSize: Ui.text
                            anchors.verticalCenter: parent.verticalCenter
                        }
                    }
                    MouseArea {
                        anchors.fill: parent
                        enabled: item.on
                        cursorShape: Qt.PointingHandCursor
                        onClicked: { pop.close(); item.modelData.run() }
                    }
                }
            }
        }
    }
}
