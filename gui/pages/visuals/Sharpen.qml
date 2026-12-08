import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Sharpen: detail brought back, before and after side by side.
PageView {
    id: root
    subtitle: qsTr("toolinfo.sharpen")

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        CompareView { compare: page.parts.compare; afterLabel: qsTr("sharpen.sharpened") }
    }

    Section {
        iconName: "focus"
        title: qsTr("sharpen.sharpen")
        Choice { variable: page.vars.method_var; model: page.methodChoices; Layout.fillWidth: true }
        GridLayout {
            Layout.fillWidth: true
            columns: 2
            columnSpacing: Ui.s5
            Slider { Layout.fillWidth: true; label: qsTr("sharpen.amount"); variable: page.vars.amount_var; from: 0.05; to: 1.0; step: 0.05 }
            Slider {
                Layout.fillWidth: true
                label: qsTr("sharpen.radius_unsharp")
                variable: page.vars.radius_var; from: 3; to: 13; step: 2
                enabled: page.vars.method_var.value === page.methodChoices[1]
                opacity: enabled ? 1 : 0.45
            }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Repeater {
                model: page.presets
                delegate: Button {
                    required property var modelData
                    small: true
                    text: modelData.text
                    kind: Math.abs(page.vars.amount_var.value - modelData.value) < 0.001 ? "primary" : "normal"
                    onClicked: page.vars.amount_var.value = modelData.value
                }
            }
        }
        Check { text: qsTr("sharpen.edges_only"); variable: page.vars.edges_var }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("sharpen.sharpen_2"); iconName: "focus" }
    LogView { Layout.fillWidth: true; log: page.log }
}
