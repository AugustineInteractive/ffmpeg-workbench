import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Loudness Normalizer: measured, then brought to a standard in two passes.
PageView {
    id: root
    subtitle: qsTr("loudness.subtitle")
    readonly property var report: page ? page.parts.report : null
    readonly property bool busy: report ? report.busy : false

    Section {
        iconName: "files"
        title: qsTr("common.files")
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
    }

    Section {
        iconName: "gauge"
        title: qsTr("downsizer.target")
        Choice { variable: page.vars.preset_var; model: page.targetChoices; Layout.fillWidth: true }
        GridLayout {
            Layout.fillWidth: true
            columns: 3
            columnSpacing: Ui.s5
            rowSpacing: Ui.s1
            Label { text: qsTr("loudness.loudness_lufs"); Layout.fillWidth: true }
            Label { text: qsTr("loudness.true_peak_dbtp"); Layout.fillWidth: true }
            Label { text: qsTr("loudness.range_lu"); Layout.fillWidth: true }
            Field { variable: page.vars.i_var; mono: true; implicitWidth: 110 }
            Field { variable: page.vars.tp_var; mono: true; implicitWidth: 110 }
            Field { variable: page.vars.lra_var; mono: true; implicitWidth: 110 }
        }
        FormRow {
            label: qsTr("loudness.audio_track")
            Choice { variable: page.vars.track_var; model: page.parts.tracks.items; Layout.fillWidth: true }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s3
            Button {
                text: root.busy ? qsTr("loudness.measuring") : qsTr("loudness.analyse")
                iconName: "scan-search"
                enabled: !root.busy
                onClicked: page.analyse()
                Layout.alignment: Qt.AlignTop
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

    Section {
        iconName: "file-output"
        title: qsTr("section.output")
        OutputRow { box: page.parts.out_row }
    }
    RenderButton { page: root.page; text: qsTr("loudness.normalise"); iconName: "gauge" }
    LogView { Layout.fillWidth: true; log: page.log }
}
