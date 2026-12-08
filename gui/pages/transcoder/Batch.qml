import QtQuick
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Batch Processor: one operation - or any tool - on many files at once.
PageView {
    id: root
    subtitle: qsTr("batch.desc_subtitle")

    Section {
        iconName: "files"
        title: qsTr("section.input_files")
        FileList {
            list: page.parts.files
            addText: qsTr("batch.add_files")
            folderText: qsTr("batch.add_folder")
            hint: page.countText
        }
        Check { text: qsTr("batch.include_subfolders"); variable: page.vars.subfolders_var; Layout.fillWidth: true }
        FormRow {
            label: qsTr("batch.folder_types")
            Field { variable: page.vars.types_var; Layout.fillWidth: true }
        }
    }

    Section {
        iconName: "settings-2"
        title: qsTr("batch.operation_section")
        FormRow {
            label: qsTr("batch.operation")
            Choice { variable: page.vars._op_var; model: page.opChoices; Layout.fillWidth: true }
        }
        FormRow {
            visible: page.op === "reencode" || page.op === "to_mp4" || page.op === "resize"
            label: qsTr("common.crf")
            Field { variable: page.vars._crf_var; implicitWidth: 70; mono: true }
            Label { text: qsTr("rotate_flip.preset") }
            Choice { variable: page.vars._preset_var; model: page.speedChoices }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            visible: page.op === "resize"
            label: qsTr("batch.target_resolution")
            Choice { variable: page.vars._res_var; model: page.resolutionChoices }
            Hint { text: qsTr("batch.scale_down_keeps_aspect_ratio"); Layout.fillWidth: true }
        }
        FormRow {
            visible: page.op === "preset"
            label: qsTr("batch.preset")
            Choice { variable: page.vars._preset_name_var; model: page.presetChoices; Layout.fillWidth: true }
        }
        FormRow {
            visible: page.op === "downsize"
            label: qsTr("batch.size_limit_mb")
            Field { variable: page.vars._mb_var; implicitWidth: 90; mono: true }
            Item { Layout.fillWidth: true }
        }
        ColumnLayout {
            visible: page.op === "tool"
            Layout.fillWidth: true
            spacing: Ui.s3
            WhatChooser { chooser: page.parts.tools.qmlChooser }
            FormRow {
                label: qsTr("automation.name_pattern")
                labelWidth: 150
                Field { variable: page.parts.tools.patternVar; Layout.fillWidth: true; mono: true }
            }
            Hint { text: qsTr("automation.pattern_hint"); Layout.fillWidth: true }
        }
    }

    Section {
        iconName: "folder-output"
        title: qsTr("common.output")
        FileRow { box: page.parts._out_var_box; label: qsTr("common.output_folder") }
        Hint { text: qsTr("batch.output_files_are_saved_as_originalname_batch_ext"); Layout.fillWidth: true }
        Check { text: qsTr("batch.skip_files_already_done"); variable: page.vars.skip_done_var; Layout.fillWidth: true }
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: Ui.s3
        RenderButton { page: root.page; text: qsTr("batch.process_all_files"); iconName: "layers"; Layout.fillWidth: false }
        Button { text: qsTr("batch.cancel"); iconName: "circle-stop"; kind: "danger"; onClicked: page.cancel_batch() }
        Item { Layout.fillWidth: true }
    }
    LogView { Layout.fillWidth: true; log: page.log; lines: 8 }
}
