import QtQuick
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Image Watermark: a logo on a video - placed, sized, faded, moving.
PageView {
    id: root
    subtitle: qsTr("image_watermark.add_a_logo_or_badge_on_top")
    readonly property string place: { page.vars.place_var.value; return page.place() }

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        FileRow { box: page.parts.logo_row; label: qsTr("image_watermark.logo_image") }
        PlacePreview {
            compare: page.parts.compare
            videoWidth: page.video.w
            videoHeight: page.video.h
            label: qsTr("image_watermark.with_logo")
            hint: qsTr("watermark.click_to_place")
            onPlaced: (fx, fy) => page.placeAt(fx, fy)
        }
    }

    Section {
        iconName: "stamp"
        title: qsTr("image_watermark.placement")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s3
            Choice { variable: page.vars.place_var; model: page.placeChoices; implicitWidth: 240 }
            Row {
                spacing: Ui.s2
                visible: root.place === "custom"
                Label { text: "X %"; anchors.verticalCenter: parent.verticalCenter }
                Field { variable: page.vars.cx_var; implicitWidth: 70; mono: true }
                Label { text: "Y %"; anchors.verticalCenter: parent.verticalCenter }
                Field { variable: page.vars.cy_var; implicitWidth: 70; mono: true }
            }
        }
        GridLayout {
            Layout.fillWidth: true
            columns: 3
            columnSpacing: Ui.s5
            Slider { Layout.fillWidth: true; label: qsTr("image_watermark.width_of_video"); variable: page.vars.size_var; from: 2; to: 80; step: 1 }
            Slider { Layout.fillWidth: true; label: qsTr("pip.opacity_section"); variable: page.vars.opacity_var; from: 0.05; to: 1.0; step: 0.05 }
            Slider { Layout.fillWidth: true; label: qsTr("image_watermark.margin"); variable: page.vars.margin_var; from: 0; to: 15; step: 0.5 }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Check { text: qsTr("image_watermark.only_from"); variable: page.vars.window_var }
            SpanFields { span: page.parts.window }
            Row {
                spacing: Ui.s2
                Label { text: qsTr("image_watermark.fade_s"); anchors.verticalCenter: parent.verticalCenter }
                Field { variable: page.vars.fade_var; implicitWidth: 70; mono: true }
            }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s3
            Label { text: qsTr("image_watermark.see_through"); height: Ui.control }
            Repeater {
                model: page.clearChoices
                delegate: Radio {
                    required property var modelData
                    text: modelData.text
                    value: modelData.value
                    variable: page.vars.clear_var
                    height: Ui.control
                }
            }
        }
    }

    KeyframePanel { keys: page.parts.motion }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("image_watermark.add_logo"); iconName: "stamp" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
