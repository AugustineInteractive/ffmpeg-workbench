import QtQuick
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Framerate Interpolator: a new frame rate made smoothly, or true slow motion.
PageView {
    id: root
    subtitle: qsTr("toolinfo.fps_interpolator")
    readonly property bool slow: !!page.vars.slowmo_var.value
    readonly property bool motion: page.vars.method_var.value === page.methodChoices[0]

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        Hint { text: page.about; visible: text !== ""; Layout.fillWidth: true }
        Rectangle {
            Layout.fillWidth: true
            visible: page.steadyText !== ""
            implicitHeight: steadyRow.implicitHeight + Ui.s3 * 2
            radius: Ui.radiusSmall
            color: Skin.c.warnSoft
            RowLayout {
                id: steadyRow
                anchors.fill: parent
                anchors.margins: Ui.s3
                spacing: Ui.s3
                Icon { name: "triangle-alert"; size: 16; color: Skin.c.warn; Layout.alignment: Qt.AlignTop }
                Label { text: qsTr("scaler.variable_frame_rate_note"); Layout.fillWidth: true }
                Button { text: page.steadyText; iconName: "activity"; onClicked: page.make_steady() }
            }
        }
    }

    Section {
        iconName: "gauge"
        title: qsTr("scaler.frame_rate")
        FormRow {
            label: qsTr("scaler.new_frame_rate")
            PickField { variable: page.vars.fps_var; model: page.rateChoices; Layout.preferredWidth: 140; Layout.fillWidth: false; tip: "" }
            Label { text: "fps"; dim: true }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("sync.method_label")
            Choice { variable: page.vars.method_var; model: page.methodChoices; Layout.fillWidth: true }
        }
        Check {
            text: Ui.fmt(qsTr("scaler.use_all_processor_cores_for_motion_interpolation"), {value: page.cores})
            variable: page.vars.parallel_var
            enabled: root.motion
            Layout.fillWidth: true
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Check { text: qsTr("scaler.slow_motion_play"); variable: page.vars.slowmo_var }
            PickField {
                variable: page.vars.factor_var; model: page.factorChoices
                Layout.preferredWidth: 100; Layout.fillWidth: false; tip: ""
                enabled: root.slow; opacity: enabled ? 1 : 0.5
            }
            Label {
                text: qsTr("scaler.slower_new_frames_are_made_in_between")
                Layout.fillWidth: true
                opacity: root.slow ? 1 : 0.5
            }
        }
        FormRow {
            label: qsTr("scaler.slow_motion_audio")
            enabled: root.slow
            opacity: enabled ? 1 : 0.5
            Flow {
                Layout.fillWidth: true
                spacing: Ui.s4
                Radio { text: qsTr("scaler.slow_it_down_too_same_pitch"); variable: page.vars.audio_var; value: "slow" }
                Radio { text: qsTr("scaler.remove_it"); variable: page.vars.audio_var; value: "none" }
            }
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("scaler.change_frame_rate"); iconName: "gauge" }
    LogView { Layout.fillWidth: true; log: page.log }
}
