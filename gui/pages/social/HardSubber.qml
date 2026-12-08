import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// Hard-Subber: subtitles burned into the picture, seen in the preview first.
PageView {
    id: root
    subtitle: qsTr("hard_subber.subtitle")
    readonly property bool external: page.vars.track_var.value === page.trackChoices[0]

    Section {
        iconName: "files"
        title: qsTr("common.files")
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        FormRow {
            label: qsTr("hard_subber.subtitles")
            labelWidth: 150
            Choice { variable: page.vars.track_var; model: page.trackChoices; Layout.fillWidth: true }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            FileRow { box: page.parts.sub_row; label: qsTr("hard_subber.subtitle_file"); enabled: root.external; opacity: enabled ? 1 : 0.5 }
            Button {
                iconName: "pencil"
                text: qsTr("hard_subber.edit_subtitles")
                B.ToolTip.text: qsTr("hard_subber.edit_subtitles_tip")
                onClicked: page.editSubtitles()
                Layout.alignment: Qt.AlignTop
            }
        }
        FormRow {
            label: qsTr("hard_subber.shift")
            labelWidth: 150
            Field { variable: page.vars.shift_var; implicitWidth: 90; mono: true }
            Hint { text: qsTr("hard_subber.shift_hint"); Layout.fillWidth: true }
        }
    }

    Section {
        Preview {
            preview: page.parts.preview
            controls: false
            Layout.fillWidth: true
            Layout.preferredHeight: Math.round(width * 9 / 16)
            Layout.maximumHeight: 380
        }
        Slider {
            Layout.fillWidth: true
            variable: page.vars.pos_var
            from: 0
            to: Math.max(0.01, page.parts.preview.length)
            step: 0.01
        }
    }

    Section {
        iconName: "type"
        title: qsTr("hard_subber.style_srt_vtt_or_override_ass")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s3
            FormRow {
                width: 300
                label: qsTr("hard_subber.font_label")
                labelWidth: 90
                Choice { variable: page.vars.font_var; model: page.fontChoices; Layout.fillWidth: true }
            }
            FormRow {
                width: 300
                label: qsTr("hard_subber.position_label")
                labelWidth: 90
                Choice { variable: page.vars.position_var; model: page.positionChoices; Layout.fillWidth: true }
            }
            Row {
                spacing: Ui.s2
                Label { text: qsTr("hard_subber.text"); height: Ui.control }
                ColourButton { colour: page.parts.col_btn }
                Item { width: Ui.s3; height: 1 }
                Label { text: qsTr("hard_subber.outline_box"); height: Ui.control }
                ColourButton { colour: page.parts.out_btn }
            }
        }
        GridLayout {
            Layout.fillWidth: true
            columns: 3
            columnSpacing: Ui.s5
            Slider { Layout.fillWidth: true; label: qsTr("hard_subber.size_label"); variable: page.vars.size_var; from: 10; to: 48; step: 1 }
            Slider { Layout.fillWidth: true; label: qsTr("hard_subber.outline_label"); variable: page.vars.outline_var; from: 0; to: 6; step: 0.5 }
            Slider { Layout.fillWidth: true; label: qsTr("hard_subber.margin"); variable: page.vars.margin_var; from: 0; to: 120; step: 1 }
        }
        Check { text: qsTr("hard_subber.background_box"); variable: page.vars.box_var }
        Check { text: qsTr("hard_subber.apply_this_style_to_ass_subtitles_too"); variable: page.vars.override_var }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("hard_subber.burn_subtitles"); iconName: "flame" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
