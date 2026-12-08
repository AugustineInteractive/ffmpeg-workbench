import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Beauty & Skin: faces found, followed and retouched.
PageView {
    id: root

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        CompareView { compare: page.parts.compare; afterLabel: qsTr("beauty.after"); playable: false }
    }

    Section {
        iconName: "sparkles"
        title: qsTr("beauty.retouch")
        GridLayout {
            Layout.fillWidth: true
            columns: 2
            columnSpacing: Ui.s5
            Repeater {
                model: page.sliders
                delegate: RowLayout {
                    required property var modelData
                    Layout.fillWidth: true
                    Layout.columnSpan: modelData.key === "lips" ? 2 : 1
                    spacing: Ui.s3
                    Slider {
                        Layout.fillWidth: true
                        label: modelData.label
                        variable: modelData.var
                        from: 0; to: 1; step: 0.05
                    }
                    ColourButton { visible: modelData.key === "lips"; colour: page.parts.lip_colour }
                }
            }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Repeater {
                model: page.presets
                delegate: Button {
                    required property string modelData
                    small: true
                    text: modelData
                    onClicked: page.preset(modelData)
                }
            }
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("beauty.render"); iconName: "sparkles" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
