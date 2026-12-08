import QtQuick
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Speed Ramper: one speed all the way, or a smooth curve through points.
PageView {
    id: root
    subtitle: qsTr("speed_ramp.subtitle")
    readonly property bool ramp: page.vars.mode_var.value === "ramp"

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
    }

    Section {
        iconName: "gauge"
        title: qsTr("speed_ramp.speed_mode_section")
        RowLayout {
            spacing: Ui.s5
            Radio { text: qsTr("speed_ramp.constant_option"); variable: page.vars.mode_var; value: "constant" }
            Radio { text: qsTr("speed_ramp.speed_ramp_smooth_curve"); variable: page.vars.mode_var; value: "ramp" }
        }
        // one speed
        ColumnLayout {
            visible: !root.ramp
            Layout.fillWidth: true
            spacing: Ui.s2
            Slider {
                Layout.fillWidth: true
                label: qsTr("speed_ramp.speed_multiplier_label")
                variable: page.vars.speed_var; from: 0.1; to: 16; step: 0.05; suffix: "×"
            }
            Flow {
                Layout.fillWidth: true
                spacing: Ui.s1
                Repeater {
                    model: page.quickSpeeds
                    delegate: Button {
                        required property var modelData
                        small: true
                        text: modelData.text
                        kind: Math.abs(Number(page.vars.speed_var.value) - modelData.value) < 0.001 ? "primary" : "normal"
                        onClicked: page.quickSpeed(modelData.value)
                    }
                }
            }
        }
        // a curve
        ColumnLayout {
            visible: root.ramp
            Layout.fillWidth: true
            spacing: Ui.s2
            RowLayout {
                Layout.fillWidth: true
                spacing: Ui.s2
                Label { text: qsTr("common.preset") }
                Choice {
                    variable: page.vars.preset_var
                    model: page.presetChoices
                    Layout.fillWidth: true
                    onActivated: page.presetChosen()
                }
                Button { iconName: "plus"; text: qsTr("speed_ramp.add_point_button"); onClicked: page.addPoint() }
            }
            SpeedCurve { graph: page.graph; Layout.fillWidth: true; Layout.preferredHeight: 150 }
            RowLayout {
                spacing: Ui.s2
                Label { dim: true; text: "#"; Layout.preferredWidth: 28 }
                Label { dim: true; text: qsTr("speed_ramp.time_header"); Layout.preferredWidth: 160 }
                Label { dim: true; text: qsTr("speed_ramp.speed"); Layout.preferredWidth: 110 }
            }
            Repeater {
                model: page.points
                delegate: RowLayout {
                    id: row
                    required property var modelData
                    required property int index
                    spacing: Ui.s2
                    Label { text: String(row.index + 1); Layout.preferredWidth: 28; dim: true }
                    Field {
                        id: timeField
                        text: row.modelData.time
                        mono: true
                        Layout.preferredWidth: 160
                        onTextEdited: page.editPoint(row.index, timeField.text, speedField.text)
                    }
                    Field {
                        id: speedField
                        text: row.modelData.speed
                        mono: true
                        Layout.preferredWidth: 110
                        onTextEdited: page.editPoint(row.index, timeField.text, speedField.text)
                    }
                    Button { kind: "ghost"; small: true; iconName: "x"; onClicked: page.removePoint(row.index) }
                }
            }
        }
    }

    Section {
        iconName: "film"
        title: qsTr("speed_ramp.frames_sound").trim()
        FormRow {
            label: qsTr("speed_ramp.slow_motion_frames"); labelWidth: 170
            Choice { variable: page.vars.slowmo_var; model: page.slowmoChoices; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("crossfader.audio"); labelWidth: 170
            Choice { variable: page.vars.audio_var; model: page.audioChoices; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("speed_ramp.fit_label"); labelWidth: 170
            Field { variable: page.parts.fit.length_var_qml; implicitWidth: 110; onAccepted: page.parts.fit.fit() }
            Button { text: qsTr("speed_ramp.fit_button"); onClicked: page.parts.fit.fit() }
            Hint { text: qsTr("speed_ramp.fit_hint"); Layout.fillWidth: true }
        }
        Text {
            text: page.result
            visible: text !== ""
            color: Skin.c.accent
            font.family: Ui.mono
            font.pixelSize: Ui.text
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("speed_ramp.apply_button"); iconName: "fast-forward" }
    LogView { Layout.fillWidth: true; log: page.log }
}
