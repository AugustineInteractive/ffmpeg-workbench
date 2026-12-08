import QtQuick
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Resolution Scaler: any size, the shape kept or filled, the right scaler for the direction.
PageView {
    id: root
    subtitle: qsTr("scaler.subtitle")

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        Hint { text: page.about; visible: text !== ""; Layout.fillWidth: true }
    }

    Section {
        iconName: "scaling"
        title: qsTr("scaler.scale_options_section")
        FormRow {
            label: qsTr("hard_subber.size_label")
            Choice { variable: page.vars.size_var; model: page.sizeChoices }
            Field { visible: page.custom; variable: page.vars.w_var; implicitWidth: 80; mono: true }
            Label { visible: page.custom; text: "×"; dim: true }
            Field { visible: page.custom; variable: page.vars.h_var; implicitWidth: 80; mono: true }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("smart_reframe.shape")
            Choice { variable: page.vars.shape_var; model: page.shapeChoices; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("sync.method_label")
            Choice { variable: page.vars.method_var; model: page.methodChoices; Layout.fillWidth: true }
        }
        Slider { Layout.fillWidth: true; label: qsTr("scaler.sharpen"); variable: page.vars.sharpen_var; from: 0; to: 1; step: 0.05 }
        Hint { text: qsTr("scaler.when_upscaling_with_lanczos_bicubic_or_gpu"); Layout.fillWidth: true }
        Notice { text: page.result; iconName: "scaling" }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("scaler.scale_video"); iconName: "scaling" }
    LogView { Layout.fillWidth: true; log: page.log }
}
