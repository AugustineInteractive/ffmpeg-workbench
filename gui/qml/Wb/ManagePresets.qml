import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore

// Rename, delete and order one tool's presets.
B.Popup {
    id: root
    property var presets: null
    property int picked: 0
    parent: B.Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(480, parent ? parent.width - 80 : 480)
    modal: true
    focus: true
    padding: Ui.s5
    readonly property var names: presets ? presets.names : []
    B.Overlay.modal: Rectangle { color: "#99000000" }
    background: Rectangle { radius: Ui.radiusLarge; color: Skin.c.raised; border.color: Skin.c.lineStrong }
    contentItem: ColumnLayout {
        spacing: Ui.s3
        Heading { text: qsTr("my_presets.manage_title") }
        Hint { text: qsTr("my_presets.manage_hint"); Layout.fillWidth: true }
        RowLayout {
            spacing: Ui.s3
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 260
                radius: Ui.radiusSmall
                color: Skin.c.field
                border.color: Skin.c.line
                ListView {
                    anchors.fill: parent
                    anchors.margins: 2
                    clip: true
                    model: root.names
                    delegate: Rectangle {
                        required property var modelData
                        required property int index
                        width: ListView.view.width
                        height: 32
                        radius: Ui.radiusSmall - 2
                        color: index === root.picked ? Skin.c.accentSoft : "transparent"
                        Label { anchors.fill: parent; anchors.leftMargin: Ui.s2; text: modelData; wrapMode: Text.NoWrap; elide: Text.ElideRight }
                        MouseArea { anchors.fill: parent; onClicked: root.picked = index; onDoubleClicked: root.presets.rename(modelData) }
                    }
                }
            }
            ColumnLayout {
                Layout.alignment: Qt.AlignTop
                spacing: Ui.s2
                Button { Layout.fillWidth: true; iconName: "arrow-up"; text: qsTr("my_presets.up"); onClicked: { root.presets.move(root.picked, -1); root.picked = Math.max(0, root.picked - 1) } }
                Button { Layout.fillWidth: true; iconName: "arrow-down"; text: qsTr("my_presets.down"); onClicked: { root.presets.move(root.picked, 1); root.picked = Math.min(root.names.length - 1, root.picked + 1) } }
                Button { Layout.fillWidth: true; iconName: "pencil"; text: qsTr("my_presets.rename"); enabled: root.names.length > 0; onClicked: root.presets.rename(root.names[root.picked]) }
                Button { Layout.fillWidth: true; iconName: "trash-2"; kind: "danger"; text: qsTr("my_presets.delete"); enabled: root.names.length > 0; onClicked: { root.presets.delete(root.names[root.picked]); root.picked = Math.max(0, Math.min(root.picked, root.names.length - 2)) } }
            }
        }
        Button { Layout.alignment: Qt.AlignRight; text: qsTr("my_presets.close"); onClicked: root.close() }
    }
}
