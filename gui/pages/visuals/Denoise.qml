import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Denoise: noise, grain and compression mush cleaned, before and after side by side.
PageView {
    id: root

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        CompareView { compare: page.parts.compare; afterLabel: qsTr("denoise.denoised") }
    }

    Section {
        iconName: "sparkles"
        title: qsTr("denoise.denoise")
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s3
            Choice { variable: page.vars.method_var; model: page.methodChoices; Layout.fillWidth: true }
            Hint { text: page.gpuNote; visible: text !== ""; Layout.maximumWidth: 280; wrapMode: Text.Wrap }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s5
            Slider {
                Layout.fillWidth: true
                label: qsTr("region_blur.strength_col")
                variable: page.vars.strength_var; from: 1; to: 10; step: 0.5
            }
            Flow {
                Layout.preferredWidth: 330
                spacing: Ui.s2
                Repeater {
                    model: page.presets
                    delegate: Button {
                        required property var modelData
                        small: true
                        text: modelData.text
                        kind: Math.abs(page.vars.strength_var.value - modelData.value) < 0.001 ? "primary" : "normal"
                        onClicked: page.preset(modelData.value)
                    }
                }
            }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s5
            Check { text: qsTr("denoise.deblock"); variable: page.vars.deblock_var }
            Check { text: qsTr("denoise.deband"); variable: page.vars.deband_var }
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("denoise.denoise_2"); iconName: "sparkles" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
