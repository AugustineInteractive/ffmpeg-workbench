import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Picture-in-Picture: one video inside another, placed, shaped, timed, moved.
PageView {
    id: root
    subtitle: qsTr("pip.put_one_video_inside_another")

    Section {
        iconName: "files"
        title: qsTr("common.files")
        FileRow { box: page.parts.bg_row; label: qsTr("pip.background_video") }
        FileRow { box: page.parts.fg_row; label: qsTr("pip.inset_video") }
    }

    Section {
        CompareView { compare: page.parts.compare; afterLabel: qsTr("pip.result") }
    }

    Section {
        iconName: "picture-in-picture-2"
        title: qsTr("pip.inset")
        GridLayout {
            Layout.fillWidth: true
            columns: 3
            columnSpacing: Ui.s5
            Slider { Layout.fillWidth: true; label: qsTr("pip.width_of_background"); variable: page.vars.size_var; from: 5; to: 90; step: 1; suffix: "%" }
            Slider { Layout.fillWidth: true; label: qsTr("image_watermark.margin"); variable: page.vars.margin_var; from: 0; to: 15; step: 0.5 }
            Slider { Layout.fillWidth: true; label: qsTr("pip.opacity_section"); variable: page.vars.opacity_var; from: 0.1; to: 1.0; step: 0.05 }
        }
        FormRow {
            label: qsTr("side_by_side.label_position_label")
            Choice { variable: page.vars.place_var; model: page.lists.positions }
            Label { text: "X %"; Layout.leftMargin: Ui.s3; enabled: page.customPlace; opacity: enabled ? 1 : 0.5 }
            Field { variable: page.vars.cx_var; implicitWidth: 64; mono: true; enabled: page.customPlace }
            Label { text: "Y %"; enabled: page.customPlace; opacity: enabled ? 1 : 0.5 }
            Field { variable: page.vars.cy_var; implicitWidth: 64; mono: true; enabled: page.customPlace }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("pip.border_px")
            Field { variable: page.vars.border_var; implicitWidth: 64; mono: true }
            ColourButton { colour: page.parts.colour_btn }
            Label { text: qsTr("pip.rounded_corners_px"); Layout.leftMargin: Ui.s4 }
            Field { variable: page.vars.radius_var; implicitWidth: 64; mono: true }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("pip.shape")
            Choice { variable: page.vars.shape_var; model: page.lists.shapes }
            Label { text: qsTr("pip.soft_edge"); Layout.leftMargin: Ui.s4 }
            Field { variable: page.vars.feather_var; implicitWidth: 64; mono: true }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("pip.blend")
            Choice { variable: page.vars.blend_var; model: page.lists.blends }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("pip.crop")
            Repeater {
                model: 4
                delegate: RowLayout {
                    required property int index
                    spacing: Ui.s1
                    Label { text: page.lists.crops[index]; dim: true; Layout.leftMargin: index > 0 ? Ui.s3 : 0 }
                    Field { variable: page.cropVars[index]; implicitWidth: 56; mono: true }
                }
            }
            Item { Layout.fillWidth: true }
        }
    }

    Section {
        iconName: "clock"
        title: qsTr("watermark.when")
        FormRow {
            label: qsTr("pip.show_from")
            SpanFields { span: page.parts.window; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("titles.animation")
            Choice { variable: page.vars.anim_var; model: page.lists.anims }
            Label { text: qsTr("pip.animation_duration_label"); Layout.leftMargin: Ui.s4 }
            Field { variable: page.vars.anim_dur_var; implicitWidth: 64; mono: true }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("transitions.sound")
            Choice { variable: page.vars.audio_var; model: page.lists.audio; Layout.preferredWidth: 240 }
            Item { Layout.fillWidth: true }
        }
    }

    KeyframePanel { keys: page.parts.motion }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("pip.make_picture_in_picture"); iconName: "picture-in-picture-2" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
