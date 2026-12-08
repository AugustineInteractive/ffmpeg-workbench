import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// The Video Downloader's history: what was downloaded (kept between sessions);
// a double click shows a download in its folder.
Section {
    id: root
    property var history: null

    RowLayout {
        Layout.fillWidth: true
        spacing: Ui.s2
        Button {
            kind: "ghost"
            iconName: root.history && root.history.shown ? "chevron-down" : "chevron-right"
            text: qsTr("youtube.download_history")
            onClicked: root.history.toggle()
        }
        Item { Layout.fillWidth: true }
        Button { kind: "ghost"; small: true; iconName: "trash-2"; text: qsTr("youtube.clear_history"); onClicked: root.history.clear() }
    }
    Rectangle {
        visible: root.history && root.history.shown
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
                Label { text: qsTr("youtube.col_date"); font.weight: Font.DemiBold; Layout.preferredWidth: 150 }
                Label { text: qsTr("youtube.col_title"); font.weight: Font.DemiBold; Layout.fillWidth: true }
                Label { text: qsTr("youtube.col_duration"); font.weight: Font.DemiBold; Layout.preferredWidth: 80 }
                Label { text: qsTr("youtube.col_file"); font.weight: Font.DemiBold; Layout.preferredWidth: 220 }
            }
            ListView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                model: root.history ? root.history.rows : []
                B.ScrollBar.vertical: B.ScrollBar {}
                delegate: Rectangle {
                    id: entry
                    required property var modelData
                    width: ListView.view.width
                    height: 24
                    color: hover.hovered ? Skin.c.accentSoft : "transparent"
                    HoverHandler { id: hover }
                    TapHandler { onDoubleTapped: root.history.open_file(entry.modelData.file) }
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: Ui.s2
                        spacing: Ui.s2
                        Text { text: entry.modelData.date; color: Skin.c.textDim; Layout.preferredWidth: 150; font.pixelSize: Ui.textSmall; font.family: Ui.mono }
                        Text { text: entry.modelData.title; color: Skin.c.fieldText; elide: Text.ElideRight; Layout.fillWidth: true; font.pixelSize: Ui.textSmall }
                        Text { text: entry.modelData.duration; color: Skin.c.textDim; Layout.preferredWidth: 80; font.pixelSize: Ui.textSmall }
                        Text { text: entry.modelData.file; color: Skin.c.textDim; elide: Text.ElideMiddle; Layout.preferredWidth: 220; font.pixelSize: Ui.textSmall }
                    }
                }
            }
        }
    }
}
