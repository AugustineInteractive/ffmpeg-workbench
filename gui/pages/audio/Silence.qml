import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Silence Remover: the pauses in a talk cut out, or sped up.
PageView {
    id: root
    subtitle: qsTr("toolinfo.silence")
    readonly property var report: page ? page.parts.report : null
    readonly property bool busy: report ? report.busy : false

    Section {
        iconName: "files"
        title: qsTr("common.files")
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
    }

    Section {
        iconName: "audio-waveform"
        title: qsTr("silence.detection")
        GridLayout {
            Layout.fillWidth: true
            columns: 3
            columnSpacing: Ui.s5
            rowSpacing: Ui.s1
            Label { text: qsTr("silence.silence_below_db"); Layout.fillWidth: true }
            Label { text: qsTr("silence.shortest_pause_s"); Layout.fillWidth: true }
            Label { text: qsTr("silence.keep_around_speech_s"); Layout.fillWidth: true }
            Field { variable: page.vars.thr_var; mono: true; implicitWidth: 110 }
            Field { variable: page.vars.min_var; mono: true; implicitWidth: 110 }
            Field { variable: page.vars.pad_var; mono: true; implicitWidth: 110 }
            Hint { text: qsTr("silence.30_noisy_room_45_studio"); Layout.fillWidth: true }
            Hint { text: qsTr("silence.pauses_shorter_than_this_stay"); Layout.fillWidth: true }
            Hint { text: qsTr("silence.breathing_room"); Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("silence.the_pauses")
            Choice { variable: page.parts.pauses.text; model: page.parts.pauses.labels }
            Item { Layout.fillWidth: true }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s3
            Button {
                text: root.busy ? qsTr("silence.listening") : qsTr("silence.analyse")
                iconName: "scan-search"
                enabled: !root.busy
                onClicked: page.analyse()
            }
            Label {
                text: root.report ? root.report.text : ""
                visible: text !== ""
                color: Skin.c.accent
                font.family: Ui.mono
                Layout.fillWidth: true
            }
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("silence.remove_silences"); iconName: "scissors" }
    LogView { Layout.fillWidth: true; log: page.log }
}
