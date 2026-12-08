import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// The Video Downloader's batch queue: links pasted, queued, downloaded in turn.
Section {
    id: root
    property var batch: null
    iconName: "list-video"
    title: qsTr("youtube.batch_queue")

    Hint { text: qsTr("youtube.paste_urls_one_per_line") }
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: 90
        radius: Ui.radiusSmall
        color: Skin.c.field
        border.color: links.activeFocus ? Skin.c.focus : Skin.c.line
        B.ScrollView {
            anchors.fill: parent
            anchors.margins: 1
            B.TextArea {
                id: links
                text: root.batch ? root.batch.typedVar.value : ""
                onTextChanged: if (root.batch && text !== root.batch.typedVar.value) root.batch.typedVar.value = text
                color: Skin.c.fieldText
                font.family: Ui.mono
                font.pixelSize: Ui.textSmall
                background: null
                selectByMouse: true
            }
        }
    }
    RowLayout {
        spacing: Ui.s2
        Button { iconName: "plus"; text: qsTr("youtube.add_urls"); onClicked: root.batch.add_typed() }
        Button { kind: "ghost"; iconName: "x"; text: qsTr("btn.clear"); onClicked: root.batch.clear() }
    }
    Rectangle {
        Layout.fillWidth: true
        Layout.preferredHeight: 150
        radius: Ui.radiusSmall
        color: Skin.c.field
        border.color: Skin.c.line
        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 1
            spacing: 0
            RowLayout {
                Layout.fillWidth: true
                Layout.margins: Ui.s2
                spacing: Ui.s2
                Label { text: qsTr("youtube.col_title"); font.weight: Font.DemiBold; Layout.preferredWidth: 220 }
                Label { text: qsTr("youtube.col_link"); font.weight: Font.DemiBold; Layout.fillWidth: true }
                Label { text: qsTr("youtube.col_status"); font.weight: Font.DemiBold; Layout.preferredWidth: 120 }
            }
            ListView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                model: root.batch ? root.batch.queued : []
                B.ScrollBar.vertical: B.ScrollBar {}
                delegate: RowLayout {
                    required property var modelData
                    width: ListView.view.width
                    height: 24
                    spacing: Ui.s2
                    Text { text: modelData[0]; color: Skin.c.fieldText; elide: Text.ElideRight; Layout.preferredWidth: 220; Layout.leftMargin: Ui.s2; font.pixelSize: Ui.textSmall }
                    Text { text: modelData[1]; color: Skin.c.textDim; elide: Text.ElideMiddle; Layout.fillWidth: true; font.pixelSize: Ui.textSmall; font.family: Ui.mono }
                    Text { text: modelData[2]; color: Skin.c.accent; Layout.preferredWidth: 120; font.pixelSize: Ui.textSmall }
                }
            }
        }
    }
    RowLayout {
        spacing: Ui.s2
        Button { kind: "primary"; iconName: "download"; text: qsTr("youtube.download_all"); enabled: root.batch && !root.batch.busy; onClicked: root.batch.download_all() }
        Button { kind: "danger"; iconName: "square"; text: qsTr("youtube.stop_batch"); enabled: root.batch && root.batch.busy; onClicked: root.batch.stop() }
    }
}
