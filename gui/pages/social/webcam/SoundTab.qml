import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// The microphone, the voice changer, and how loud the videos' own sound is.
ColumnLayout {
    id: root
    property var page: null
    readonly property var snd: page.parts.sound
    spacing: Ui.s3
    FormRow {
        label: qsTr("webcam.mic")
        labelWidth: 220
        Choice { Layout.fillWidth: true; variable: root.snd.vars.mic; model: root.snd.micChoices }
    }
    FormRow {
        label: qsTr("webcam.voice_label")
        labelWidth: 220
        Choice { variable: root.snd.vars.voice; model: root.snd.voiceChoices }
    }
    Slider { Layout.fillWidth: true; label: qsTr("webcam.pitch"); variable: root.snd.vars.pitch; from: -12; to: 12; step: 1 }
    Slider { Layout.fillWidth: true; label: qsTr("webcam.mic_volume"); variable: root.snd.vars.mic_volume; from: 0; to: 3; step: 0.05 }
    Slider { Layout.fillWidth: true; label: qsTr("webcam.video_volume"); variable: root.snd.vars.video_volume; from: 0; to: 1.5; step: 0.05 }
    Button { text: qsTr("webcam.try_voice"); iconName: "mic"; onClicked: root.snd.try_voice() }
}
