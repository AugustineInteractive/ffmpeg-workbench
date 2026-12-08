import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Audio Sync Shifter: the sound moved earlier or later, or its drift fixed.
PageView {
    id: root
    subtitle: qsTr("sync.fix_out_of_sync_sound")

    Section {
        iconName: "files"
        title: qsTr("common.files")
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
    }

    Section {
        iconName: "timer"
        title: qsTr("sync.shift")
        FormRow {
            label: qsTr("sync.move_the_sound_by_seconds")
            labelWidth: 240
            Field { variable: page.vars.offset_var; mono: true; implicitWidth: 110 }
            Hint { text: qsTr("sync.positive_later_sound_was_early_negative_earlier"); Layout.fillWidth: true }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s1
            Repeater {
                model: page.nudges
                delegate: Button {
                    required property var modelData
                    small: true
                    text: modelData.text
                    onClicked: page.nudge(modelData.value)
                }
            }
        }
        FormRow {
            label: qsTr("loudness.audio_track")
            labelWidth: 240
            Choice { variable: page.vars.track_var; model: page.parts.tracks.items; Layout.fillWidth: true }
        }
        Check { text: qsTr("sync.lossless_instant_re_times_the_track_without"); variable: page.vars.lossless_var; Layout.fillWidth: true }
        FormRow {
            label: qsTr("sync.drift_by_the_end")
            labelWidth: 240
            Field { variable: page.vars.drift_var; mono: true; implicitWidth: 110 }
            Hint { text: qsTr("sync.drift_hint"); Layout.fillWidth: true }
        }
    }

    Section {
        iconName: "file-output"
        title: qsTr("section.output")
        OutputRow { box: page.parts.out_row }
    }
    RenderButton { page: root.page; text: qsTr("sync.apply"); iconName: "timer" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
