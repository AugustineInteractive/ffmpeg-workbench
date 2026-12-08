import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Colour Match: one clip's colours made like another's.
PageView {
    id: root
    subtitle: qsTr("color_match.subtitle")

    Section {
        iconName: "files"
        title: qsTr("section.input_clips")
        FileRow { box: page.parts.src_row; label: qsTr("color_match.clip_to_fix"); labelWidth: 170 }
        Hint { text: qsTr("color_match.source_hint"); Layout.leftMargin: 178; Layout.fillWidth: true }
        FileRow { box: page.parts.ref_row; label: qsTr("color_match.reference_look"); labelWidth: 170 }
        Hint { text: qsTr("color_match.reference_hint"); Layout.leftMargin: 178; Layout.fillWidth: true }
        CompareView { compare: page.parts.compare; afterLabel: qsTr("color_match.matched") }
    }

    Section {
        iconName: "sliders-horizontal"
        title: qsTr("color_match.match_options_section")
        Slider {
            Layout.fillWidth: true
            label: qsTr("color_match.strength_label")
            variable: page.vars.strength_var; from: 0; to: 1; step: 0.05
        }
        FormRow {
            label: qsTr("color_match.channels_label")
            labelWidth: 170
            Repeater {
                model: ["R", "G", "B"]
                delegate: Check {
                    required property string modelData
                    text: modelData
                    font.weight: Font.Bold
                    variable: page.channelVars[modelData]
                }
            }
            Check {
                Layout.leftMargin: Ui.s4
                Layout.fillWidth: true
                text: qsTr("color_match.match_contrast_too")
                variable: page.vars.contrast_var
                enabled: page.parts.method.text.value === page.parts.method.labels[0]
            }
        }
        FormRow {
            label: qsTr("color_match.method_label")
            labelWidth: 170
            Choice { variable: page.parts.method.text; model: page.parts.method.labels; Layout.fillWidth: true }
        }
    }

    Section {
        iconName: "microscope"
        title: qsTr("color_match.statistics_section")
        Hint { visible: page.statRows.length === 0; text: qsTr("color_match.choose_both") }
        RowLayout {
            visible: page.statRows.length > 0
            spacing: Ui.s4
            Label { dim: true; text: qsTr("color_match.channel"); Layout.preferredWidth: 90 }
            Label { dim: true; text: qsTr("color_match.clip_mean_spread"); Layout.preferredWidth: 220 }
            Label { dim: true; text: qsTr("color_match.reference_mean_spread") }
        }
        Repeater {
            model: page.statRows
            delegate: RowLayout {
                required property var modelData
                spacing: Ui.s4
                Text {
                    Layout.preferredWidth: 90
                    text: modelData.ch
                    font.bold: true
                    font.pixelSize: Ui.text
                    color: modelData.ch === "R" ? Skin.c.bad : modelData.ch === "G" ? Skin.c.ok : Skin.c.accent
                }
                Text { text: modelData.clip; color: Skin.c.text; font.family: Ui.mono; font.pixelSize: Ui.text; Layout.preferredWidth: 220 }
                Text { text: modelData.ref; color: Skin.c.text; font.family: Ui.mono; font.pixelSize: Ui.text }
            }
        }
        Button {
            iconName: page.analysing ? "loader" : "microscope"
            text: page.analysing ? qsTr("loudness.analysing_2") : qsTr("color_match.analyse_button")
            enabled: !page.analysing
            onClicked: page.analyse()
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("color_match.apply_button"); iconName: "pipette" }
    LogView { Layout.fillWidth: true; log: page.log }
}
