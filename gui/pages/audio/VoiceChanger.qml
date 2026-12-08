import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Voice Changer: a voice made higher, deeper, robotic, on the radio...
PageView {
    id: root
    subtitle: qsTr("voice_changer.subtitle")
    headerExtra: [
        Button { text: qsTr("common.surprise_me"); iconName: "dices"; onClicked: page.surprise() }
    ]

    Section {
        iconName: "files"
        title: qsTr("common.files")
        FileRow { box: page.parts.src_row; label: qsTr("webm_maker.input") }
    }

    Section {
        iconName: "audio-lines"
        title: qsTr("voice_changer.effect")
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s3
            Choice { variable: page.vars.preset_var; model: page.presetChoices; Layout.fillWidth: true }
            Button { text: qsTr("voice_changer.preview_12_s"); iconName: "headphones"; onClicked: page.preview() }
        }
        Slider {
            Layout.fillWidth: true
            Layout.maximumWidth: 440
            label: qsTr("voice_changer.custom_pitch_semitones")
            variable: page.vars.semi_var; from: -12; to: 12; step: 0.5
        }
        Check { text: qsTr("voice_changer.keep_the_voice_s_character_formants_sounds"); variable: page.vars.formant_var; Layout.fillWidth: true }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Check { id: only; text: qsTr("voice_changer.only_between"); variable: page.vars.span_on }
            SpanFields { span: page.parts.span; enabled: only.checked; opacity: enabled ? 1 : 0.5; Layout.fillWidth: true }
        }
    }

    Section {
        iconName: "file-output"
        title: qsTr("section.output")
        OutputRow { box: page.parts.out_row }
        Hint { text: qsTr("voice_changer.save_as_mp3_wav_flac_m4a_for"); Layout.fillWidth: true }
    }
    RenderButton { page: root.page; text: qsTr("voice_changer.apply_button"); iconName: "audio-lines" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
