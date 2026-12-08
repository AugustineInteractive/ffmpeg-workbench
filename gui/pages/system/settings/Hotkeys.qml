import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// Settings > Hotkeys: every action, where it works, its key and an alternative.
ColumnLayout {
    id: root
    property var page: null
    readonly property var part: page ? page.parts.hotkeys : null
    readonly property string chosen: part ? part.chosen : ""
    spacing: Ui.s4

    function change(slot) {
        if (root.chosen === "") return
        catcher.ask(root.chosen, slot)
    }

    Section {
        iconName: "keyboard"
        hint: qsTr("hotkeys.intro")
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Field {
                variable: root.part ? root.part.vars.search_var : null
                placeholderText: qsTr("hotkeys.search")
                Layout.fillWidth: true
                Layout.minimumWidth: 160
            }
            Button { text: qsTr("hotkeys.change"); enabled: root.chosen !== ""; onClicked: root.change(0) }
            Button { text: qsTr("hotkeys.change_alt"); enabled: root.chosen !== ""; onClicked: root.change(1) }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { iconName: "x"; text: qsTr("hotkeys.clear"); enabled: root.chosen !== ""; onClicked: root.part.clear() }
            Button { iconName: "rotate-ccw"; text: qsTr("hotkeys.reset_one"); enabled: root.chosen !== ""; onClicked: root.part.resetOne() }
            Item { Layout.fillWidth: true }
            Button { kind: "ghost"; iconName: "rotate-ccw"; text: qsTr("hotkeys.reset_all"); onClicked: root.part.resetAll() }
        }

        // the list: a heading for where they work, then each action and its keys
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 470
            radius: Ui.radiusSmall
            color: Skin.c.field
            border.color: Skin.c.line
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 1
                spacing: 0
                RowLayout {
                    Layout.fillWidth: true
                    Layout.leftMargin: Ui.s3
                    Layout.rightMargin: Ui.s3 + 10
                    Layout.preferredHeight: 30
                    spacing: Ui.s2
                    Text { text: qsTr("hotkeys.action"); color: Skin.c.textDim; font.pixelSize: Ui.textSmall; font.weight: Font.DemiBold; Layout.fillWidth: true }
                    Text { text: qsTr("hotkeys.key"); color: Skin.c.textDim; font.pixelSize: Ui.textSmall; font.weight: Font.DemiBold; Layout.preferredWidth: 140 }
                    Text { text: qsTr("hotkeys.alt"); color: Skin.c.textDim; font.pixelSize: Ui.textSmall; font.weight: Font.DemiBold; Layout.preferredWidth: 140 }
                }
                Rectangle { Layout.fillWidth: true; height: 1; color: Skin.c.line }
                ListView {
                    id: list
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    model: root.part ? root.part.rows : []
                    boundsBehavior: Flickable.StopAtBounds
                    B.ScrollBar.vertical: B.ScrollBar {}
                    delegate: Item {
                        id: row
                        required property var modelData
                        readonly property bool picked: !modelData.group && modelData.id === root.chosen
                        width: list.width
                        height: modelData.group ? 34 : 30
                        Rectangle {
                            anchors.fill: parent
                            anchors.leftMargin: 4
                            anchors.rightMargin: 4
                            radius: 4
                            color: row.picked ? Skin.c.accentSoft : rowArea.containsMouse && !row.modelData.group ? Skin.c.cardHover : "transparent"
                        }
                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: Ui.s3
                            anchors.rightMargin: Ui.s3
                            spacing: Ui.s2
                            Text {
                                text: row.modelData.name
                                color: row.modelData.group ? Skin.c.accent : Skin.c.text
                                font.pixelSize: row.modelData.group ? Ui.textSmall : Ui.text
                                font.weight: row.modelData.group ? Font.Bold : Font.Normal
                                font.capitalization: row.modelData.group ? Font.AllUppercase : Font.MixedCase
                                Layout.fillWidth: true
                                Layout.leftMargin: row.modelData.group ? 0 : Ui.s3
                                elide: Text.ElideRight
                            }
                            KeyCap { text: row.modelData.key; visible: !row.modelData.group; Layout.preferredWidth: 140 }
                            KeyCap { text: row.modelData.alt; visible: !row.modelData.group; Layout.preferredWidth: 140 }
                        }
                        MouseArea {
                            id: rowArea
                            anchors.fill: parent
                            hoverEnabled: true
                            enabled: !row.modelData.group
                            onClicked: root.part.chosen = row.modelData.id
                            onDoubleClicked: function(mouse) {
                                root.part.chosen = row.modelData.id
                                root.change(mouse.x > row.width - 140 - Ui.s3 ? 1 : 0)
                            }
                        }
                    }
                }
            }
        }
    }

    KeyCatcher {
        id: catcher
        objectName: "keyCatcher"
        part: root.part
    }
}
