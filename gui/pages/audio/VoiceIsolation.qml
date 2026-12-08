import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Voice Isolation: background noise taken out of speech.
PageView {
    id: root
    subtitle: qsTr("toolinfo.voice_isolation")
    readonly property string method: page ? page.vars.method_var.value : ""
    readonly property bool custom: page ? page.vars.model_var.value === page.customChoice : false

    Section {
        iconName: "files"
        title: qsTr("common.files")
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
    }

    Section {
        iconName: "mic"
        title: qsTr("voice_isolation.method")
        spacing: Ui.s2
        Repeater {
            model: page.methodChoices
            delegate: Radio {
                required property var modelData
                text: modelData.text
                value: modelData.value
                variable: page.vars.method_var
            }
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.topMargin: Ui.s2
            spacing: Ui.s3
            enabled: root.method === "neural"
            opacity: enabled ? 1 : 0.5
            FormRow {
                label: qsTr("common.model")
                labelWidth: 150
                Choice { variable: page.vars.model_var; model: page.modelChoices; Layout.fillWidth: true }
            }
            FileRow {
                visible: root.custom
                box: page.parts.custom_row
                label: qsTr("voice_isolation.custom_model")
            }
            Slider {
                Layout.fillWidth: true
                Layout.maximumWidth: 440
                label: qsTr("voice_isolation.keep_some_original_sound_more_natural")
                variable: page.vars.blend_var; from: 0; to: 0.8; step: 0.05
            }
        }
        RowLayout {
            spacing: Ui.s2
            enabled: root.method === "fft"
            opacity: enabled ? 1 : 0.5
            Label { text: qsTr("voice_isolation.fft_noise_floor_db") }
            Field { variable: page.vars.floor_var; mono: true; implicitWidth: 80 }
            Item { width: Ui.s3 }
            Label { text: qsTr("voice_isolation.reduction_db") }
            Field { variable: page.vars.red_var; mono: true; implicitWidth: 80 }
        }
        Check { text: qsTr("voice_isolation.remove_low_rumble_80_hz_high_pass"); variable: page.vars.rumble_var }
        RowLayout {
            spacing: Ui.s2
            Button { text: qsTr("voice_changer.preview_12_s"); iconName: "headphones"; onClicked: page.preview() }
            Button { text: qsTr("voice_isolation.hear_removed"); iconName: "ear"; onClicked: page.previewRemoved() }
        }
    }

    Section {
        iconName: "file-output"
        title: qsTr("section.output")
        OutputRow { box: page.parts.out_row }
    }
    RenderButton { page: root.page; text: qsTr("voice_isolation.clean_up"); iconName: "mic" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
