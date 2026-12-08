import QtQuick
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Freeze Frame: the picture held on a moment, with a flash, black & white, a caption.
PageView {
    id: root
    subtitle: qsTr("freeze_frame.pause_the_picture_on_a_moment_with")

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        Preview {
            preview: page.parts.preview
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(380, width * 9 / 16)
        }
        CutBar { range: page.parts.timeline; ticks: page.marks; barHeight: 64 }
    }

    Section {
        iconName: "pause"
        title: qsTr("freeze_frame.freeze")
        Repeater {
            model: page.modeChoices
            delegate: RowLayout {
                required property var modelData
                Layout.fillWidth: true
                spacing: Ui.s3
                Radio {
                    text: modelData.text
                    variable: page.vars.mode_var
                    value: modelData.value
                    Layout.preferredWidth: 200
                }
                Hint { text: modelData.blurb; Layout.fillWidth: true }
            }
        }
        FormRow {
            label: qsTr("freeze_frame.at")
            MomentField { moment: page.parts.at }
            Hint { text: qsTr("freeze_frame.follows"); Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("freeze_frame.hold_for_s")
            Field { variable: page.vars.hold_var; implicitWidth: 70; mono: true }
        }
        FormRow {
            label: qsTr("freeze_frame.also_freeze_at")
            Label { text: page.momentsText; dim: true; Layout.fillWidth: true; font.family: Ui.mono }
        }
        Flow {
            Layout.fillWidth: true
            Layout.leftMargin: 180 + Ui.s3
            spacing: Ui.s2
            Button { small: true; text: qsTr("freeze_frame.add_this_moment"); onClicked: page.addMoment() }
            Button { small: true; kind: "ghost"; iconName: "x"; text: qsTr("freeze_frame.clear_moments"); onClicked: page.clearMoments() }
        }
        FormRow {
            label: qsTr("transitions.sound")
            Choice { variable: page.vars.audio_var; model: page.audioChoices; Layout.fillWidth: true; Layout.preferredWidth: 200 }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s5
            Check { text: qsTr("freeze_frame.white_flash"); variable: page.vars.flash_var }
            Check { text: qsTr("freeze_frame.black_white_while_frozen"); variable: page.vars.mono_var }
        }
        FormRow {
            label: qsTr("freeze_frame.caption_while_frozen")
            Field { variable: page.vars.caption_var; Layout.fillWidth: true; Layout.preferredWidth: 200 }
        }
        Slider {
            Layout.fillWidth: true
            label: qsTr("freeze_frame.slow_zoom_in_while_frozen")
            variable: page.vars.zoom_var; from: 0; to: 50; step: 1
            suffix: "%"
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("freeze_frame.create"); iconName: "pause" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
