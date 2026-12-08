import QtQuick
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Audio Mixer: up to 8 tracks over a video, each with its own fader.
PageView {
    id: root
    subtitle: qsTr("mixer.subtitle")

    Section {
        iconName: "files"
        title: qsTr("common.files")
        FileRow { box: page.parts.vid_row; label: qsTr("common.source_video") }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s4
            Check { text: qsTr("mixer.include_original_checkbox"); variable: page.vars.keep_vid_audio_var }
            Slider {
                Layout.fillWidth: true
                Layout.maximumWidth: 300
                label: qsTr("mixer.volume_label")
                variable: page.vars.vid_audio_vol_var; from: 0; to: 2; step: 0.05
                enabled: !!page.vars.keep_vid_audio_var.value
                opacity: enabled ? 1 : 0.45
            }
        }
    }

    Section {
        iconName: "sliders-vertical"
        title: qsTr("mixer.tracks") + "  ·  " + page.countText
        Repeater {
            model: page.trackList
            delegate: MixerTrack {
                required property var modelData
                track: modelData
                types: page.typeChoices
            }
        }
        RowLayout {
            spacing: Ui.s2
            Button { text: qsTr("mixer.add_track_button"); iconName: "plus"; onClicked: page.addTrack() }
            Button { text: qsTr("mixer.remove_last_button"); iconName: "minus"; onClicked: page.removeLastTrack(); enabled: page.trackList.length > 0 }
        }
    }

    Section {
        iconName: "audio-waveform"
        title: qsTr("mixer.master_volume_label")
        Slider {
            Layout.fillWidth: true
            Layout.maximumWidth: 440
            label: qsTr("mixer.master_volume_label")
            variable: page.vars.master_vol_var; from: 0; to: 2; step: 0.05
        }
        Check { text: qsTr("mixer.normalize_checkbox"); variable: page.vars.normalize_var }
        Check { text: qsTr("mixer.duck_music"); variable: page.vars.duck_var }
        Hint { text: qsTr("mixer.duck_hint"); Layout.fillWidth: true; Layout.leftMargin: 28 }
    }

    Section {
        iconName: "file-output"
        title: qsTr("section.output")
        FormRow {
            label: qsTr("mixer.output_format_label")
            labelWidth: 150
            Choice { variable: page.parts.out_fmt.text; model: page.parts.out_fmt.labels }
            Item { Layout.fillWidth: true }
        }
        OutputRow { box: page.parts.out_row }
    }
    RenderButton { page: root.page; text: qsTr("mixer.mix_button"); iconName: "sliders-vertical" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
