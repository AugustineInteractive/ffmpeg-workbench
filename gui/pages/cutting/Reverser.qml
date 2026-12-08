import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Video Reverser: backwards, one section backwards, boomerangs and ping-pong loops.
PageView {
    id: root
    subtitle: qsTr("reverser.backwards_playback_boomerangs_and_ping_pong_loop")
    readonly property bool full: page.vars.mode_var.value === "full"

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        Preview {
            preview: page.parts.preview
            visible: page.parts.preview.source !== ""
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(360, width * 9 / 16)
        }
    }

    Section {
        iconName: "rewind"
        title: qsTr("voice_changer.effect")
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
                    Layout.preferredWidth: 240
                }
                Hint { text: modelData.blurb; Layout.fillWidth: true }
            }
        }
        FormRow {
            visible: !root.full
            label: qsTr("reverser.section_from")
            SpanFields { span: page.parts.section }
        }
        FormRow {
            visible: !root.full && page.vars.mode_var.value === "pingpong"
            label: qsTr("reverser.repeats")
            Field { variable: page.vars.repeat_var; implicitWidth: 70; mono: true }
        }
        FormRow {
            label: qsTr("reverser.backwards_speed")
            Field { variable: page.vars.speed_var; implicitWidth: 70; mono: true }
            Hint { text: qsTr("reverser.backwards_speed_hint"); Layout.fillWidth: true }
        }
        Check { text: qsTr("reverser.reverse_the_sound_too_otherwise_the_output"); variable: page.vars.audio_var }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("reverser.create"); iconName: "rewind" }
    LogView { Layout.fillWidth: true; log: page.log }
}
