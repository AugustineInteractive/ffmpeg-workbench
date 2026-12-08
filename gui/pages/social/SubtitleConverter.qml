import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Subtitle Converter: a subtitle file, or a video's text track, into another format.
PageView {
    id: root
    subtitle: qsTr("subtitle_converter.subtitle")

    Section {
        iconName: "files"
        title: qsTr("common.files")
        FileRow { box: page.parts.src_row; label: qsTr("subtitle_converter.source") }
        FormRow {
            visible: page.trackChoices.length > 0
            label: qsTr("subtitle_converter.track")
            labelWidth: 150
            Choice { variable: page.vars.track_var; model: page.trackChoices; Layout.fillWidth: true }
        }
        Hint { text: page.note; visible: text !== ""; Layout.fillWidth: true }
    }

    Section {
        iconName: "captions"
        title: qsTr("subtitle_converter.convert_to")
        Repeater {
            model: page.formatChoices
            delegate: Radio {
                required property var modelData
                text: modelData.text
                value: modelData.value
                variable: page.vars.fmt_var
            }
        }
    }

    Section {
        iconName: "timer"
        title: qsTr("subtitle_converter.timing_optional")
        FormRow {
            label: qsTr("subtitle_converter.move_by_s")
            Field { variable: page.vars.shift_var; implicitWidth: 100; mono: true }
            Hint { text: qsTr("subtitle_converter.negative_earlier"); Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("subtitle_converter.frame_rate_fix")
            Choice { variable: page.vars.rate_var; model: page.rateChoices; Layout.fillWidth: true }
        }
        Check { text: qsTr("subtitle_converter.remove_hearing_impaired"); variable: page.vars.clean_var }
        Hint { text: qsTr("subtitle_converter.remove_hearing_impaired_hint"); Layout.fillWidth: true; Layout.leftMargin: 26 }
    }

    Section {
        iconName: "file-output"
        title: qsTr("common.output")
        OutputRow { box: page.parts.out_row }
    }

    RenderButton { page: root.page; text: qsTr("subtitle_converter.convert"); iconName: "repeat" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
