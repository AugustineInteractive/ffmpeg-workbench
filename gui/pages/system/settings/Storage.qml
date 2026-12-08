import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// Settings > Storage: what the app keeps on this computer, how big, emptying it.
ColumnLayout {
    id: root
    property var page: null
    readonly property var part: page ? page.parts.storage : null
    readonly property string chosen: part ? part.chosen : ""
    readonly property int nameWidth: Math.min(260, width * 0.4)
    readonly property int sizeWidth: 90
    spacing: Ui.s4

    Section {
        iconName: "hard-drive"
        hint: qsTr("storage.intro")
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: Math.max(120, list.contentHeight + 34)
            radius: Ui.radiusSmall
            color: Skin.c.field
            border.color: Skin.c.line
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 1
                spacing: 0
                Row {
                    Layout.fillWidth: true
                    Layout.leftMargin: Ui.s3
                    Layout.rightMargin: Ui.s3
                    Layout.preferredHeight: 30
                    spacing: Ui.s3
                    Text { width: root.nameWidth; height: 30; verticalAlignment: Text.AlignVCenter; text: qsTr("storage.what"); color: Skin.c.textDim; font.pixelSize: Ui.textSmall; font.weight: Font.DemiBold }
                    Text { width: root.sizeWidth; height: 30; verticalAlignment: Text.AlignVCenter; text: qsTr("storage.size"); color: Skin.c.textDim; font.pixelSize: Ui.textSmall; font.weight: Font.DemiBold }
                    Text { height: 30; verticalAlignment: Text.AlignVCenter; text: qsTr("storage.where"); color: Skin.c.textDim; font.pixelSize: Ui.textSmall; font.weight: Font.DemiBold }
                }
                Rectangle { Layout.fillWidth: true; height: 1; color: Skin.c.line }
                ListView {
                    id: list
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    interactive: false
                    model: root.part ? root.part.rows : []
                    delegate: Item {
                        id: row
                        required property var modelData
                        width: list.width
                        height: 32
                        Rectangle {
                            anchors.fill: parent
                            anchors.margins: 2
                            radius: 4
                            color: row.modelData.iid === root.chosen ? Skin.c.accentSoft : area.containsMouse ? Skin.c.cardHover : "transparent"
                        }
                        Row {
                            anchors.fill: parent
                            anchors.leftMargin: Ui.s3
                            anchors.rightMargin: Ui.s3
                            spacing: Ui.s3
                            Row {
                                width: root.nameWidth
                                height: parent.height
                                spacing: Ui.s2
                                leftPadding: row.modelData.child ? Ui.s4 : 0
                                Icon { name: row.modelData.child ? "file" : "folder"; size: 15; color: Skin.c.textDim; anchors.verticalCenter: parent.verticalCenter }
                                Text {
                                    width: root.nameWidth - parent.leftPadding - 15 - Ui.s2
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: row.modelData.name; color: Skin.c.text; font.pixelSize: Ui.text; elide: Text.ElideRight
                                }
                            }
                            Text {
                                width: root.sizeWidth
                                anchors.verticalCenter: parent.verticalCenter
                                text: row.modelData.size; color: Skin.c.text; font.pixelSize: Ui.text; font.family: Ui.mono
                            }
                            Text {
                                width: parent.width - root.nameWidth - root.sizeWidth - 2 * Ui.s3
                                anchors.verticalCenter: parent.verticalCenter
                                text: row.modelData.where; color: Skin.c.textDim; font.pixelSize: Ui.textSmall; elide: Text.ElideMiddle
                            }
                        }
                        MouseArea {
                            id: area
                            anchors.fill: parent
                            hoverEnabled: true
                            onClicked: root.part.chosen = row.modelData.iid
                            onDoubleClicked: { root.part.chosen = row.modelData.iid; root.part.openChosen() }
                        }
                    }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { iconName: "folder-open"; text: qsTr("storage.open"); enabled: root.chosen !== ""; onClicked: root.part.openChosen() }
            Button { iconName: "trash-2"; text: qsTr("storage.empty"); enabled: root.chosen !== ""; onClicked: root.part.emptyChosen() }
            Button { kind: "ghost"; iconName: "refresh-cw"; text: qsTr("storage.refresh"); onClicked: root.part.refresh() }
            Item { Layout.fillWidth: true }
        }
        StatusLine { part: root.part }
    }
}
