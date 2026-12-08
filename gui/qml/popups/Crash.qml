import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// Something went wrong (gui.kit.crash.Crash): what, the details, Copy, the log.
B.Popup {
    id: root
    property var model: null
    parent: B.Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(760, parent.width - 80)
    height: Math.min(480, parent.height - 80)
    modal: true
    padding: Ui.s5
    onClosed: if (model) model.close()
    Connections { target: root.model; function onClosing() { root.close(); root.destroy(300) } }
    background: Rectangle { radius: Ui.radiusLarge; color: Skin.c.raised; border.color: Skin.c.bad }
    contentItem: ColumnLayout {
        spacing: Ui.s3
        RowLayout {
            spacing: Ui.s3
            Icon { name: "bug"; size: 24; color: Skin.c.bad }
            Heading { text: root.model ? root.model.title : ""; Layout.fillWidth: true }
        }
        Label { text: root.model ? root.model.summary : ""; Layout.fillWidth: true }
        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            radius: Ui.radiusSmall
            color: Skin.c.console
            border.color: Skin.c.line
            B.ScrollView {
                anchors.fill: parent
                anchors.margins: 1
                B.TextArea {
                    readOnly: true
                    text: root.model ? root.model.details : ""
                    color: Skin.c.consoleText
                    font.family: Ui.mono
                    font.pixelSize: Ui.textSmall
                    wrapMode: TextEdit.NoWrap
                    selectByMouse: true
                    background: null
                }
            }
        }
        RowLayout {
            Button { iconName: "copy"; text: qsTr("crash.copy_details"); onClicked: root.model.copy() }
            Button { iconName: "folder-open"; text: qsTr("crash.open_log_folder"); onClicked: root.model.openLogFolder() }
            Item { Layout.fillWidth: true }
            Button { kind: "primary"; text: qsTr("btn.close"); onClicked: root.model.close() }
        }
    }
    Component.onCompleted: open()
}
