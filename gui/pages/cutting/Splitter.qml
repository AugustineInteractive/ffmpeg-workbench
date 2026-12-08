import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Manual Multi-Splitter: several parts of one video, each saved as its own file.
PageView {
    id: root
    subtitle: qsTr("splitter.subtitle")
    readonly property bool loaded: page.timeline.length > 0

    Connections {
        target: root.page
        function onClipPlay(start, end) { pv.playRange(start, end) }
    }

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
    }

    Section {
        iconName: "scissors"
        title: qsTr("splitter.timeline_section")
        ClipPreview {
            id: pv
            owner: root.page
            preview: page.parts.preview
            visible: root.loaded
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(360, width * 9 / 16)
        }
        CutBar { range: page.timeline; bands: page.bands }
        Hint { text: page.info; font.family: Ui.mono; Layout.fillWidth: true }
        Hint { text: qsTr("splitter.drag_the_green_red_handles_to_a"); Layout.fillWidth: true }
    }

    Section {
        iconName: "list"
        title: Ui.fmt(qsTr("splitter.clips_up_to_n"), { n: page.maxClips })
        Check { text: qsTr("splitter.stream_copy_checkbox"); variable: page.vars.copy_mode }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { iconName: "plus"; text: qsTr("splitter.add_split_button"); onClicked: page.addRow() }
            Label { text: qsTr("splitter.fill_with"); height: Ui.control; wrapMode: Text.NoWrap; leftPadding: Ui.s3 }
            Field { variable: page.fillVars.parts; implicitWidth: 56; mono: true }
            Button { text: qsTr("splitter.equal_parts"); onClicked: page.fill("equal") }
            Label { text: qsTr("splitter.or_every"); height: Ui.control; wrapMode: Text.NoWrap }
            Field { variable: page.fillVars.every; implicitWidth: 64; mono: true }
            Button { text: qsTr("splitter.seconds_fill"); onClicked: page.fill("every") }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Label { text: qsTr("splitter.or_a_clip_per"); height: Ui.control; wrapMode: Text.NoWrap }
            Button { iconName: "bookmark"; text: qsTr("splitter.from_chapters"); onClicked: page.fill("chapters") }
            Button {
                iconName: "clipboard-paste"
                text: qsTr("splitter.from_clipboard")
                B.ToolTip.text: qsTr("splitter.from_clipboard_tip")
                onClicked: page.fill("clipboard")
            }
        }
        Repeater {
            model: page.rows
            delegate: Rectangle {
                id: row
                required property var modelData
                Layout.fillWidth: true
                implicitHeight: line.implicitHeight + Ui.s2 * 2
                radius: Ui.radiusSmall
                color: Skin.c.raised
                border.color: Skin.c.line
                Flow {
                    id: line
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.margins: Ui.s2
                    spacing: Ui.s2
                    Label {
                        text: row.modelData.title
                        color: Skin.c.accent
                        font.weight: Font.DemiBold
                        width: 64
                        height: Ui.control
                    }
                    Label { text: qsTr("splitter.start_label"); height: Ui.control; wrapMode: Text.NoWrap; dim: true }
                    Field { variable: row.modelData.startVar; implicitWidth: 140; mono: true }
                    Label { text: qsTr("splitter.end_label"); height: Ui.control; wrapMode: Text.NoWrap; dim: true }
                    Field { variable: row.modelData.endVar; implicitWidth: 140; mono: true }
                    Label { text: qsTr("splitter.suffix_label"); height: Ui.control; wrapMode: Text.NoWrap; dim: true }
                    Field { variable: row.modelData.suffixVar; implicitWidth: 130 }
                    Button {
                        small: true
                        iconName: "arrow-down-to-line"
                        text: qsTr("cutting.from_timeline")
                        enabled: root.loaded
                        B.ToolTip.text: qsTr("splitter.set_this_clip_to_the_range_selected")
                        onClicked: page.fromTimeline(row.modelData)
                    }
                    Button {
                        small: true; kind: "ghost"; iconName: "play"
                        enabled: root.loaded
                        B.ToolTip.text: qsTr("cutting.play_clip")
                        onClicked: page.playRow(row.modelData)
                    }
                    Button {
                        small: true; kind: "ghost"; iconName: "trash-2"
                        B.ToolTip.text: qsTr("btn.remove")
                        onClicked: page.removeRow(row.modelData)
                    }
                }
            }
        }
    }

    RenderButton { page: root.page; text: qsTr("splitter.batch_extract_button"); iconName: "split" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 8 }
}
