import QtQuick
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Format Converter: files into another container or sound format, losing nothing it needn't.
PageView {
    id: root
    subtitle: qsTr("converter.desc_subtitle")

    Section {
        iconName: "files"
        title: qsTr("section.input_files")
        FileList { list: page.parts.files }
    }

    Section {
        iconName: "repeat"
        title: qsTr("converter.sect_conversion_options")
        FormRow {
            label: qsTr("converter.lbl_output_format")
            Choice { variable: page.vars.fmt_var; model: page.formatChoices; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("converter.audio_quality_label")
            Choice {
                variable: page.vars.audio_quality_var
                model: page.qualityChoices
                enabled: page.qualityMatters
            }
            Item { Layout.fillWidth: true }
        }
        Check { text: qsTr("converter.smart_keep_streams_the_new_format_can"); variable: page.vars.copy_var; Layout.fillWidth: true }
        SoundOptions { sound: page.parts.sound }
    }

    Section {
        iconName: "folder-output"
        title: qsTr("common.output")
        FileRow { box: page.parts.out_row; label: qsTr("common.output_folder") }
        Hint { text: qsTr("converter.lbl_blank_hint"); Layout.fillWidth: true }
    }

    RenderButton { page: root.page; text: qsTr("converter.btn_convert_all"); iconName: "repeat" }
    LogView { Layout.fillWidth: true; log: page.log }
}
