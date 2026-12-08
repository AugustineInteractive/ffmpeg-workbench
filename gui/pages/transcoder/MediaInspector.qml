import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Media Inspector: everything inside a media file, and whether it's damaged.
PageView {
    id: root
    subtitle: qsTr("inspector.subtitle")

    Section {
        FileRow { box: page.parts.src_var_box; label: qsTr("common.source_file") }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { text: qsTr("inspector.copy_report"); iconName: "clipboard-copy"; enabled: page.loaded; onClicked: page.copy_report() }
            Button { text: qsTr("inspector.export_json"); iconName: "braces"; enabled: page.loaded; onClicked: page.export_json() }
            Button { text: page.checkText; iconName: "shield-check"; enabled: page.loaded; onClicked: page.check_damage() }
        }
    }

    Section {
        GridLayout {
            Layout.fillWidth: true
            columns: width > 760 ? 2 : 1
            columnSpacing: Ui.s4
            rowSpacing: Ui.s3
            ColumnLayout {
                Layout.alignment: Qt.AlignTop
                Layout.preferredWidth: 384
                Layout.maximumWidth: 384
                spacing: Ui.s2
                Preview {
                    preview: page.parts.preview
                    Layout.fillWidth: true
                    Layout.preferredHeight: width * 9 / 16
                }
                RowLayout {
                    Layout.fillWidth: true
                    visible: page.length > 0
                    spacing: Ui.s2
                    Hint { text: qsTr("inspector.scrub") }
                    B.Slider {
                        id: scrub
                        Layout.fillWidth: true
                        from: 0
                        to: Math.max(page.length, 0.01)
                        onMoved: page.parts.preview.show(value)
                        Connections {
                            target: page.parts.preview
                            function onFrameShown(at) { if (!scrub.pressed) scrub.value = at }
                        }
                        background: Rectangle {
                            x: scrub.leftPadding; y: scrub.topPadding + scrub.availableHeight / 2 - 2
                            width: scrub.availableWidth; height: 4; radius: 2; color: Skin.c.line
                            Rectangle { width: scrub.visualPosition * parent.width; height: 4; radius: 2; color: Skin.c.accent }
                        }
                        handle: Rectangle {
                            x: scrub.leftPadding + scrub.visualPosition * (scrub.availableWidth - width)
                            y: scrub.topPadding + scrub.availableHeight / 2 - 7
                            width: 14; height: 14; radius: 7; color: Skin.c.text
                        }
                    }
                }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignTop
                spacing: Ui.s3
                Label {
                    Layout.fillWidth: true
                    text: page.summary
                    font.pixelSize: Ui.textLarge
                    font.weight: Font.DemiBold
                    color: page.summaryTone === "bad" ? Skin.c.bad : page.summaryTone === "dim" ? Skin.c.textDim : Skin.c.accent
                }
                Repeater {
                    model: page.notes
                    delegate: RowLayout {
                        required property var modelData
                        Layout.fillWidth: true
                        spacing: Ui.s2
                        Icon {
                            Layout.alignment: Qt.AlignTop
                            name: modelData.level === "warn" ? "triangle-alert" : modelData.level === "ok" ? "circle-check" : "info"
                            size: 16
                            color: modelData.level === "warn" ? Skin.c.warn : modelData.level === "ok" ? Skin.c.ok : Skin.c.textDim
                        }
                        Label { text: modelData.text; Layout.fillWidth: true; dim: modelData.level === "info" }
                    }
                }
            }
        }
    }

    Section {
        Tabs {
            id: tabs
            model: [qsTr("inspector.tab_streams"), qsTr("inspector.tab_format"), qsTr("inspector.tab_chapters"),
                    qsTr("inspector.tab_tags"), qsTr("inspector.tab_json")]
        }
        StackLayout {
            Layout.fillWidth: true
            Layout.preferredHeight: 320
            currentIndex: tabs.current
            Rectangle {
                radius: Ui.radiusSmall
                color: Skin.c.field
                border.color: Skin.c.line
                ListView {
                    anchors.fill: parent
                    anchors.margins: 4
                    clip: true
                    model: page.rows
                    spacing: 2
                    boundsBehavior: Flickable.StopAtBounds
                    B.ScrollBar.vertical: B.ScrollBar {}
                    delegate: Rectangle {
                        id: srow
                        required property var modelData
                        width: ListView.view.width
                        height: col.implicitHeight + Ui.s2 * 2
                        radius: Ui.radiusSmall - 2
                        color: Skin.c.card
                        ColumnLayout {
                            id: col
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            anchors.margins: Ui.s3
                            spacing: 2
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: Ui.s2
                                Text { text: "#" + srow.modelData[0]; color: Skin.c.textDim; font.family: Ui.mono; font.pixelSize: Ui.textSmall }
                                Text { text: srow.modelData[1]; color: Skin.c.accent; font.pixelSize: Ui.text; font.weight: Font.DemiBold }
                                Text { text: srow.modelData[2]; color: Skin.c.text; font.pixelSize: Ui.text; Layout.fillWidth: true; elide: Text.ElideRight }
                                Text { text: srow.modelData[4]; color: Skin.c.textDim; font.pixelSize: Ui.textSmall }
                            }
                            Text {
                                Layout.fillWidth: true
                                text: srow.modelData[3]
                                color: Skin.c.text
                                font.pixelSize: Ui.textSmall
                                wrapMode: Text.Wrap
                            }
                            Text {
                                Layout.fillWidth: true
                                visible: text !== ""
                                text: [srow.modelData[5], srow.modelData[6]].filter(function(s) { return s !== "" }).join("  ·  ")
                                color: Skin.c.textDim
                                font.pixelSize: Ui.textSmall
                                elide: Text.ElideRight
                            }
                        }
                    }
                }
            }
            LogView { log: page.parts.format_txt }
            LogView { log: page.parts.chapters_txt }
            LogView { log: page.parts.tags_txt }
            LogView { log: page.parts.json_txt }
        }
    }
}
