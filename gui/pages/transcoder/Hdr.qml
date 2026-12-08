import QtQuick
import QtQuick.Layouts
import WbCore
import Wb
import "."

// HDR to SDR: phone and camera HDR made to look right on ordinary screens.
PageView {
    id: root
    subtitle: qsTr("hdr.make_hdr_video_from_phones_cameras_and")
    readonly property bool gpu: page.gpuOk && page.vars.engine_var.value === "gpu"

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        Notice { text: page.kindText; tone: page.kindTone; iconName: page.kindTone === "" ? "sun-moon" : (page.kindTone === "ok" ? "circle-check" : "triangle-alert") }
        CompareView {
            compare: page.parts.compare
            beforeLabel: qsTr("hdr.as_most_players_show_it")
            afterLabel: qsTr("hdr.converted")
        }
    }

    Section {
        iconName: "sun-moon"
        title: qsTr("hdr.conversion")
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s3
            Radio {
                text: qsTr("hdr.gpu_best_quality_understands_dolby_vision")
                variable: page.vars.engine_var; value: "gpu"
                enabled: page.gpuOk
            }
            Hint { text: page.gpuNote; visible: text !== ""; Layout.fillWidth: true }
            Item { Layout.fillWidth: true; visible: page.gpuNote === "" }
        }
        Radio { text: qsTr("hdr.cpu_works_on_any_computer"); variable: page.vars.engine_var; value: "cpu"; Layout.fillWidth: true }
        FormRow {
            label: qsTr("hdr.tone_curve")
            Choice { variable: page.vars.curve_var; model: page.curveChoices; Layout.fillWidth: true }
        }
        Check {
            text: qsTr("hdr.adapt_to_each_scene_s_brightness_gpu")
            variable: page.vars.adaptive_var
            enabled: root.gpu
            Layout.fillWidth: true
        }
        FormRow {
            label: qsTr("webm_maker.input")
            Choice { variable: page.vars.assume_var; model: page.assumeChoices; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("hdr.look")
            Slider { Layout.fillWidth: true; label: qsTr("hdr.brightness"); variable: page.vars.bright_var; from: -50; to: 50; step: 5 }
            Slider { Layout.fillWidth: true; label: qsTr("hdr.colour"); variable: page.vars.colour_var; from: 50; to: 150; step: 5 }
            Button { text: qsTr("hdr.reset_look"); iconName: "rotate-ccw"; small: true; Layout.alignment: Qt.AlignBottom; onClicked: page.reset_look() }
        }
    }

    OutputSection {
        encoder: page.parts.encoder
        box: page.parts.out_row
        Hint { text: qsTr("hdr.tip_hevc_or_av1_with_10_bit"); Layout.fillWidth: true }
    }
    RenderButton { page: root.page; text: qsTr("hdr.convert_to_sdr"); iconName: "sun-moon" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
