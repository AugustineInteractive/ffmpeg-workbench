import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Audio Dynamics: gate, EQ, compressor, de-esser, width and limiter, in order.
PageView {
    id: root
    subtitle: qsTr("dynamics.desc_header")

    Section {
        iconName: "files"
        title: qsTr("common.files")
        FileRow { box: page.parts.src_row; label: qsTr("common.source_file") }
        FormRow {
            label: qsTr("dynamics.lbl_quick_preset")
            labelWidth: 150
            Choice { variable: page.vars.preset_var; model: page.presetChoices; Layout.fillWidth: true }
            Button { text: qsTr("dynamics.btn_preview_10s"); iconName: "headphones"; onClicked: page.preview() }
        }
    }

    Repeater {
        model: page.stages
        delegate: Stage {
            id: stage
            required property var modelData
            title: modelData.title
            iconName: modelData.icon
            hint: modelData.hint
            on: page.switchVars[modelData.key]
            GridLayout {
                Layout.fillWidth: true
                columns: root.width > 900 ? 2 : 1
                columnSpacing: Ui.s5
                rowSpacing: Ui.s2
                Repeater {
                    model: stage.modelData.knobs
                    delegate: Slider {
                        required property var modelData
                        Layout.fillWidth: true
                        label: modelData.label
                        variable: page.knobVars[modelData.name]
                        from: modelData.lo
                        to: modelData.hi
                        step: modelData.res
                        suffix: modelData.unit
                        B.ToolTip.visible: modelData.tip !== "" && hov.hovered
                        B.ToolTip.text: modelData.tip
                        B.ToolTip.delay: 500
                        HoverHandler { id: hov }
                    }
                }
            }
        }
    }

    Hint {
        text: page.parts.chain_note.text
        font.family: Ui.mono
        Layout.fillWidth: true
        wrapMode: Text.WrapAnywhere
    }

    Section {
        iconName: "file-output"
        title: qsTr("section.output")
        OutputRow { box: page.parts.out_row }
    }
    RenderButton { page: root.page; text: qsTr("dynamics.btn_apply_dynamics"); iconName: "sliders-horizontal" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
