import QtQuick
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Watermarker: a text burnt into the picture - placed, moving, or at times.
PageView {
    id: root
    subtitle: qsTr("watermark.burn_a_text_watermark_fixed_rotated_bouncing")
    readonly property string place: { page.vars.place_var.value; return page.place() }

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        PlacePreview {
            compare: page.parts.compare
            videoWidth: page.video.w
            videoHeight: page.video.h
            label: qsTr("watermark.with_watermark")
            hint: qsTr("watermark.click_to_place")
            onPlaced: (fx, fy) => page.placeAt(fx, fy)
        }
    }

    Section {
        iconName: "type"
        title: qsTr("watermark.text")
        Field { variable: page.vars.text_var; Layout.fillWidth: true }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s3
            Choice { variable: page.vars.font_var; model: page.fontChoices; implicitWidth: 200 }
            ColourButton { colour: page.parts.col_btn }
            Check { text: qsTr("watermark.bold"); variable: page.vars.bold_var; height: Ui.control }
            Check { text: qsTr("watermark.italic"); variable: page.vars.italic_var; height: Ui.control }
            Check { text: qsTr("watermark.shadow"); variable: page.vars.shadow_var; height: Ui.control }
            Check { text: qsTr("watermark.outline"); variable: page.vars.outline_var; height: Ui.control }
        }
        GridLayout {
            Layout.fillWidth: true
            columns: 2
            columnSpacing: Ui.s5
            Slider { Layout.fillWidth: true; label: qsTr("watermark.size"); variable: page.vars.size_var; from: 12; to: 200; step: 1 }
            Slider { Layout.fillWidth: true; label: qsTr("pip.opacity_section"); variable: page.vars.opacity_var; from: 0.1; to: 1.0; step: 0.05 }
        }
    }

    Section {
        iconName: "move"
        title: qsTr("watermark.position_motion")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s3
            Choice { variable: page.vars.place_var; model: page.placeChoices; implicitWidth: 280 }
            Row {
                spacing: Ui.s2
                Label { text: qsTr("watermark.angle_2"); anchors.verticalCenter: parent.verticalCenter }
                Field { variable: page.vars.angle_var; implicitWidth: 70; mono: true }
            }
            Row {
                spacing: Ui.s2
                visible: root.place === "custom"
                Label { text: "X %"; anchors.verticalCenter: parent.verticalCenter }
                Field { variable: page.vars.cx_var; implicitWidth: 70; mono: true }
                Label { text: "Y %"; anchors.verticalCenter: parent.verticalCenter }
                Field { variable: page.vars.cy_var; implicitWidth: 70; mono: true }
            }
            Row {
                spacing: Ui.s2
                visible: root.place === "jump"
                Label { text: qsTr("watermark.jump_every_s"); anchors.verticalCenter: parent.verticalCenter }
                Field { variable: page.vars.every_var; implicitWidth: 70; mono: true }
                Check { text: qsTr("watermark.random_1_2_that"); variable: page.vars.rand_var }
            }
        }
    }

    KeyframePanel { keys: page.parts.motion }

    Section {
        iconName: "clock"
        title: qsTr("watermark.when")
        Radio { text: qsTr("watermark.the_whole_video"); variable: page.vars.always_var; value: true }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Radio { text: qsTr("watermark.only_at"); variable: page.vars.always_var; value: false }
            Field {
                variable: page.vars.ranges_var
                implicitWidth: 260
                enabled: !page.vars.always_var.value
                mono: true
            }
            Hint { text: "e.g. 0-5, 1:20-1:30"; enabled: !page.vars.always_var.value; Layout.fillWidth: true }
        }
        Check { text: qsTr("watermark.fade_in_and_out"); variable: page.vars.fade_var }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("watermark.burn_watermark"); iconName: "copyright" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
