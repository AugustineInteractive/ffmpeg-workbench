import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Audio Extractor: a video's soundtrack saved as its own file.
PageView {
    id: root
    subtitle: qsTr("extractor.save_a_video_s_soundtrack_as_its")

    Section {
        iconName: "files"
        title: qsTr("common.files")
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
    }

    Section {
        iconName: "music"
        title: qsTr("extractor.extract")
        FormRow {
            label: qsTr("common.format")
            Choice { variable: page.vars.fmt_var; model: page.formatChoices; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("extractor.track")
            Choice { variable: page.vars.track_var; model: page.parts.tracks.items; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("extractor.from_to_optional")
            SpanFields { span: page.parts.part; Layout.fillWidth: true }
        }
        Check { text: qsTr("extractor.normalise_loudness_to_16_lufs_two_pass"); variable: page.vars.norm_var }
        SoundOptions { sound: page.parts.sound }
    }

    Section {
        iconName: "file-output"
        title: qsTr("section.output")
        OutputRow { box: page.parts.out_row }
    }
    RenderButton { page: root.page; text: qsTr("extractor.extract_2"); iconName: "music" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
