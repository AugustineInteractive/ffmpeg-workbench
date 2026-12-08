import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Chapter Markers: chapter points found in the video, listed, checked, exported.
PageView {
    id: root
    subtitle: qsTr("chapter_markers.subtitle")

    Section {
        FileRow { box: page.parts.video_row; label: qsTr("common.source_video") }
        Hint { text: page.durationText; visible: text !== ""; Layout.fillWidth: true }
    }

    Section {
        iconName: "film"
        title: qsTr("chapter_markers.timeline_section")
        Preview {
            preview: page.parts.preview
            controls: false
            Layout.fillWidth: true
            Layout.preferredHeight: Math.round(width * 9 / 16)
            Layout.maximumHeight: 300
        }
        Slider {
            Layout.fillWidth: true
            variable: page.parts.scrub.posVar
            from: 0
            to: Math.max(0.01, page.parts.scrub.length)
            step: 0.001
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Label { text: qsTr("chapter_markers.current_position_label"); height: Ui.control }
            Text {
                text: page.parts.scrub.label
                height: Ui.control
                verticalAlignment: Text.AlignVCenter
                color: Skin.c.accent
                font.pixelSize: Ui.textLarge
                font.weight: Font.Bold
                font.family: Ui.mono
                width: 90
            }
            Label { text: qsTr("chapter_markers.jump_to_label"); height: Ui.control }
            Field { variable: page.parts.scrub.jumpVar; implicitWidth: 80; mono: true; onAccepted: page.parts.scrub.go() }
            Button { text: qsTr("btn.go"); onClicked: page.parts.scrub.go() }
            Repeater {
                model: [0, 10, 25, 50, 75, 90, 100]
                delegate: Button {
                    required property int modelData
                    small: true
                    text: modelData + "%"
                    onClicked: page.parts.scrub.jumpPct(modelData)
                }
            }
        }
    }

    Section {
        iconName: "bookmark-plus"
        title: qsTr("chapter_markers.mark_here_button")
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Label { text: qsTr("chapter_markers.chapter_title_label") }
            Field { variable: page.vars.new_title_var; Layout.fillWidth: true; Layout.minimumWidth: 160; onAccepted: page.markHere() }
            Button { kind: "primary"; iconName: "bookmark-plus"; text: qsTr("chapter_markers.mark_here_button"); onClicked: page.markHere() }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s3
            Button { iconName: "plus"; text: qsTr("chapter_markers.add_at_zero_button"); onClicked: page.addAtZero() }
            Row {
                spacing: Ui.s2
                Check { text: qsTr("chapter_markers.auto_number_checkbox"); variable: page.vars.autonumber_var; height: Ui.control }
                Field { variable: page.vars.prefix_var; implicitWidth: 130 }
            }
        }
    }

    Section {
        iconName: "list"
        title: qsTr("chapter_markers.chapter_list")
        Hint { text: page.countText }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s3
            ChapterList {
                id: list
                Layout.fillWidth: true
                Layout.preferredHeight: 260
                page: root.page
            }
            ColumnLayout {
                Layout.alignment: Qt.AlignTop
                Layout.fillWidth: false
                Layout.preferredWidth: 200
                spacing: Ui.s1
                Button { Layout.fillWidth: true; iconName: "pencil"; text: qsTr("chapter_markers.edit_title"); enabled: page.selected >= 0; onClicked: list.editSelected() }
                Button { Layout.fillWidth: true; iconName: "trash-2"; text: qsTr("chapter_markers.remove_button"); enabled: page.selected >= 0; onClicked: page.removeSelected() }
                Button { Layout.fillWidth: true; iconName: "arrow-up"; text: qsTr("chapter_markers.move_up_button"); enabled: page.selected > 0; onClicked: page.moveUp() }
                Button { Layout.fillWidth: true; iconName: "arrow-down"; text: qsTr("chapter_markers.move_down_button"); enabled: page.selected >= 0 && page.selected < page.chapterRows.length - 1; onClicked: page.moveDown() }
                Button { Layout.fillWidth: true; iconName: "eraser"; text: qsTr("chapter_markers.clear_all_button"); enabled: page.chapterRows.length > 0; onClicked: page.clearAll() }
                Button { Layout.fillWidth: true; iconName: "file-input"; text: qsTr("chapter_markers.import_srt"); onClicked: page.importSrt() }
                Button { Layout.fillWidth: true; iconName: "film"; text: qsTr("chapter_markers.from_the_video"); onClicked: page.fromVideo() }
            }
        }
        RowLayout {
            visible: page.issues.length === 0
            Layout.fillWidth: true
            spacing: Ui.s2
            Icon { name: "circle-check"; size: 14; color: Skin.c.ok }
            Label { text: qsTr("chapter_markers.valid_for_youtube_chapters"); color: Skin.c.ok; Layout.fillWidth: true }
        }
        Repeater {
            model: page.issues
            delegate: RowLayout {
                required property string modelData
                Layout.fillWidth: true
                spacing: Ui.s2
                Icon { name: "alert-triangle"; size: 14; color: Skin.c.warn }
                Label { text: modelData; color: Skin.c.warn; Layout.fillWidth: true }
            }
        }
    }

    Section {
        iconName: "share"
        title: qsTr("chapter_markers.export_section")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { kind: "primary"; iconName: "clipboard-copy"; text: qsTr("chapter_markers.copy_youtube_button"); onClicked: page.parts.export.copyText() }
            Button { iconName: "file-text"; text: qsTr("chapter_markers.save_txt_button"); onClicked: page.parts.export.saveTxt() }
            Button { iconName: "captions"; text: qsTr("chapter_markers.save_srt_button"); onClicked: page.parts.export.saveSrt() }
            Button { iconName: "captions"; text: qsTr("chapter_markers.save_vtt"); onClicked: page.parts.export.saveVtt() }
            Button { iconName: "braces"; text: qsTr("chapter_markers.save_json"); onClicked: page.parts.export.saveJson() }
            Button { iconName: "film"; text: qsTr("chapter_markers.embed_into_video"); onClicked: page.embed() }
        }
        Heading { text: qsTr("chapter_markers.preview_section"); font.pixelSize: Ui.text }
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: Math.max(80, desc.implicitHeight + Ui.s3 * 2)
            radius: Ui.radiusSmall
            color: Skin.c.console
            border.color: Skin.c.line
            B.TextArea {
                id: desc
                anchors.fill: parent
                readOnly: true
                selectByMouse: true
                text: page.descriptionText
                color: Skin.c.consoleText
                font.family: Ui.mono
                font.pixelSize: Ui.text
                padding: Ui.s3
                background: null
                wrapMode: TextEdit.Wrap
            }
        }
    }
    LogView { Layout.fillWidth: true; log: page.log; lines: 4 }
}
