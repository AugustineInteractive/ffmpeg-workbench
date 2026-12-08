import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Audio Replacer: a video's soundtrack replaced, mixed, added to, or removed.
PageView {
    id: root
    subtitle: qsTr("replacer.replace_or_mix_a_video_s_soundtrack")
    readonly property bool strip: page.vars.mode_var.value === page.modeChoices[3]
    readonly property bool mix: page.vars.mode_var.value === page.modeChoices[1]

    Section {
        iconName: "files"
        title: qsTr("common.files")
        FileRow { box: page.parts.src_row; label: qsTr("replacer.video") }
        FileRow { box: page.parts.audio_row; label: qsTr("replacer.new_audio"); enabled: !root.strip; opacity: enabled ? 1 : 0.5 }
    }

    Section {
        iconName: "sliders-horizontal"
        title: qsTr("replacer.options")
        FormRow {
            label: qsTr("replacer.what_to_do")
            Choice { variable: page.vars.mode_var; model: page.modeChoices; Layout.fillWidth: true }
        }
        GridLayout {
            Layout.fillWidth: true
            columns: 2
            columnSpacing: Ui.s5
            enabled: !root.strip
            opacity: enabled ? 1 : 0.5
            Slider {
                Layout.fillWidth: true
                label: qsTr("replacer.new_audio_volume")
                variable: page.vars.new_vol; from: 0; to: 2; step: 0.05
            }
            Slider {
                Layout.fillWidth: true
                label: qsTr("replacer.original_volume_mix")
                variable: page.vars.orig_vol; from: 0; to: 2; step: 0.05
                enabled: root.mix
                opacity: enabled ? 1 : 0.5
            }
        }
        FormRow {
            label: qsTr("replacer.start_the_new_audio_at_s_negative")
            labelWidth: 320
            enabled: !root.strip
            Field { variable: page.vars.offset_var; implicitWidth: 110; mono: true }
        }
        Check { text: qsTr("replacer.loop_the_new_audio_if_it_s"); variable: page.vars.loop_var; enabled: !root.strip }
        Check { text: qsTr("replacer.fade_in_and_out_1_s"); variable: page.vars.fade_var; enabled: !root.strip }
    }

    Section {
        iconName: "file-output"
        title: qsTr("common.output")
        OutputRow { box: page.parts.out_row }
    }

    RenderButton { page: root.page; text: qsTr("replacer.apply"); iconName: "replace" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 6 }
}
