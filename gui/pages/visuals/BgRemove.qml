import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Background Remover: the subject cut out by AI, the background replaced.
PageView {
    id: root
    readonly property string back: page.backKind
    readonly property bool behind: back === "image" || back === "video"

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        CompareView { compare: page.parts.compare; afterLabel: qsTr("bg_remove.after"); playable: false }
    }

    Section {
        iconName: "wand-sparkles"
        title: qsTr("bg_remove.options")
        FormRow {
            label: qsTr("bg_remove.find")
            Choice { variable: page.vars.model_var; model: page.lists.models; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("bg_remove.behind")
            Choice { variable: page.vars.back_var; model: page.lists.backgrounds; Layout.fillWidth: true }
            ColourButton { colour: page.parts.colour; visible: root.back === "colour" }
        }
        FileRow { box: page.parts.picture_row; label: qsTr("bg_remove.picture"); visible: root.behind }
        GridLayout {
            Layout.fillWidth: true
            columns: 2
            columnSpacing: Ui.s5
            Slider {
                Layout.fillWidth: true
                label: qsTr("bg_remove.blur")
                variable: page.vars.blur_var; from: 3; to: 80; step: 1
                enabled: root.back === "blur"
                opacity: enabled ? 1 : 0.5
            }
            Slider { Layout.fillWidth: true; label: qsTr("bg_remove.steady"); variable: page.vars.steady_var; from: 0; to: 0.8; step: 0.05 }
            Slider { Layout.fillWidth: true; label: qsTr("bg_remove.shrink"); variable: page.vars.shrink_var; from: 0; to: 12; step: 1 }
            Slider { Layout.fillWidth: true; label: qsTr("bg_remove.feather"); variable: page.vars.feather_var; from: 0; to: 12; step: 1 }
        }
    }

    Section {
        iconName: "sun"
        title: qsTr("bg_remove.match_title")
        enabled: root.behind
        opacity: enabled ? 1 : 0.55
        Check { text: qsTr("bg_remove.match"); variable: page.vars.match_var }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s5
            enabled: page.vars.match_var.value
            Slider { Layout.fillWidth: true; label: qsTr("bg_remove.match_strength"); variable: page.vars.match_strength; from: 0.1; to: 1.0; step: 0.05 }
            Check { text: qsTr("bg_remove.grain"); variable: page.vars.grain_var }
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("bg_remove.render"); iconName: "wand-sparkles" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
