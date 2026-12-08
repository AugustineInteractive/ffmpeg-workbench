import QtQuick
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Colour Corrector: light, tone, colour and detail, before and after.
PageView {
    id: root
    subtitle: qsTr("color_correct.exposure_tone_white_balance_and_colour_with")

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        CompareView { compare: page.parts.compare }
    }

    Section {
        iconName: "wand-sparkles"
        title: qsTr("color_correct.quick_look")
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Choice {
                id: looks
                variable: page.vars.look_var
                model: page.lookChoices
                Layout.fillWidth: true
                onActivated: function(i) { page.applyLook(page.lookChoices[i]) }
            }
            Button { iconName: "rotate-ccw"; text: qsTr("color_correct.btn_reset_all"); onClicked: page.resetAll() }
        }
        FormRow {
            label: qsTr("color_correct.auto_fix")
            labelWidth: 120
            Choice { variable: page.parts.auto_levels.text; model: page.parts.auto_levels.labels }
            Check { text: qsTr("color_correct.auto_white_balance"); variable: page.vars.auto_wb_var; Layout.fillWidth: true }
        }
        Hint { text: qsTr("color_correct.auto_hint"); Layout.fillWidth: true }
    }

    GridLayout {
        Layout.fillWidth: true
        columns: root.width > 900 ? 2 : 1
        columnSpacing: Ui.s4
        rowSpacing: Ui.s4
        Repeater {
            model: page.groups
            delegate: Section {
                required property var modelData
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                Layout.alignment: Qt.AlignTop
                iconName: modelData.icon
                title: modelData.title
                Repeater {
                    model: modelData.controls
                    delegate: ResetSlider {
                        required property var modelData
                        label: modelData.label
                        variable: page.sliderVars[modelData.key]
                        from: modelData.lo; to: modelData.hi; step: modelData.step
                        neutral: modelData.neutral
                    }
                }
            }
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("color_correct.render_grade"); iconName: "sun" }
    LogView { Layout.fillWidth: true; log: page.log }
}
