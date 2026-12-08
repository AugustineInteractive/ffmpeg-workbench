import QtQuick
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Codec Cruncher: a video re-encoded with any codec, a test piece first if wanted.
PageView {
    id: root
    subtitle: qsTr("codec.desc_subtitle")

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_file") }
        Hint { text: page.about; visible: text !== ""; Layout.fillWidth: true }
    }

    Section {
        iconName: "film"
        title: qsTr("section.video_codec")
        Check { text: qsTr("codec.copy_the_video_as_it_is_only"); variable: page.vars.copy_video; Layout.fillWidth: true }
        EncoderBox {
            encoder: page.parts.encoder
            enabled: !page.vars.copy_video.value
            opacity: enabled ? 1 : 0.5
        }
        FormRow {
            label: qsTr("screen_recorder.container")
            Choice { variable: page.vars.container_var; model: page.containerChoices; implicitWidth: 140 }
            Hint { text: qsTr("codec.auto_the_usual_one_for_the_codec"); Layout.fillWidth: true }
        }
    }

    Section {
        iconName: "audio-lines"
        title: qsTr("section.audio_codec")
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s4
            Choice { variable: page.vars.audio_var; model: page.audioChoices }
            Check { text: qsTr("codec.keep_every_audio_track_and_the_subtitles"); variable: page.vars.keep_all; Layout.fillWidth: true }
        }
        SoundOptions { sound: page.parts.sound }
    }

    OutputSection { box: page.parts.out_row }

    RenderButton { page: root.page; text: qsTr("codec.btn_encode"); iconName: "cpu" }
    Button {
        Layout.fillWidth: true
        Layout.maximumWidth: implicitWidth
        iconName: page.parts.sample_job.busy ? "square" : "timer"
        text: page.parts.sample_job.busy ? qsTr("btn.cancel") : qsTr("codec.test_first")
        onClicked: page.sample()
    }
    Notice {
        text: page.sampleText
        tone: page.sampleBusy ? "" : "ok"
        iconName: page.sampleBusy ? "hourglass" : "gauge"
    }
    LogView { Layout.fillWidth: true; log: page.log; lines: 7 }
}
