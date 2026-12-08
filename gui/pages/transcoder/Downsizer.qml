import QtQuick
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Universal Downsizer: a video made to fit a size limit, at the best quality that fits.
PageView {
    id: root
    subtitle: qsTr("downsizer.shrink_a_video_to_fit_a_size")
    readonly property bool custom: page.vars.target_var.value === page.targetChoices[page.targetChoices.length - 1]

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        Hint { text: page.about; visible: text !== ""; Layout.fillWidth: true }
    }

    Section {
        iconName: "target"
        title: qsTr("downsizer.target")
        FormRow {
            label: qsTr("downsizer.size_limit")
            Choice { variable: page.vars.target_var; model: page.targetChoices }
            Field {
                variable: page.vars._target_mb
                implicitWidth: 80
                mono: true
                visible: root.custom
            }
            Label { text: "MB"; dim: true; visible: root.custom }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("common.codec")
            Choice { variable: page.vars.codec_var; model: page.codecChoices; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("downsizer.encoding")
            Flow {
                Layout.fillWidth: true
                spacing: Ui.s4
                Radio { text: qsTr("downsizer.best_quality_two_pass_cpu"); variable: page.vars.speed_var; value: "quality" }
                Radio { text: qsTr("downsizer.fast_gpu_when_available"); variable: page.vars.speed_var; value: "fast" }
            }
        }
        FormRow {
            label: qsTr("crossfader.audio")
            Choice { variable: page.vars.audio_var; model: page.audioChoices; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("downsizer.allowed")
            Flow {
                Layout.fillWidth: true
                spacing: Ui.s4
                Check { text: qsTr("downsizer.may_lower_the_resolution"); variable: page.vars._allow_res }
                Check { text: qsTr("downsizer.may_lower_the_frame_rate_above_30"); variable: page.vars._allow_fps }
                Check { text: qsTr("downsizer.may_split_into_parts"); variable: page.vars._split }
            }
        }
        FormRow {
            label: qsTr("downsizer.trim")
            SpanFields { span: page.parts.trim; Layout.fillWidth: true }
        }
        Notice { text: page.planText; tone: page.planWarn ? "warn" : ""; iconName: page.planWarn ? "triangle-alert" : "ruler" }
    }

    OutputSection { box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("downsizer.render_button"); iconName: "minimize-2" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 7 }
}
