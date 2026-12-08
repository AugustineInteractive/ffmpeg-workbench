import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Media Generator: bars, test patterns, leaders, tones - made from nothing.
PageView {
    id: root
    subtitle: qsTr("mgen.colour_bars_test_patterns_countdown_leaders_line")

    Section {
        iconName: "flask-conical"
        title: qsTr("mgen.what_to_generate").trim()
        FormRow {
            label: qsTr("mgen.visual_pattern"); labelWidth: 170
            Choice {
                variable: page.vars.pattern_var
                model: page.patternChoices
                Layout.fillWidth: true
                onActivated: page.patternChosen()
            }
            ColourButton {
                colour: page.parts.colour_btn
                visible: page.patternCode === "color"
                Accessible.name: qsTr("green_key.colour").trim()
            }
        }
        FormRow {
            label: qsTr("common.resolution"); labelWidth: 170
            Choice { variable: page.vars.size_var; model: page.sizeChoices; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("gif_maker.frame_rate"); labelWidth: 170
            Choice { variable: page.vars.rate_var; model: page.rateChoices }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("mgen.duration_seconds"); labelWidth: 170
            Field { variable: page.vars.dur_var; implicitWidth: 110 }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("crossfader.audio"); labelWidth: 170
            Choice { variable: page.vars.audio_var; model: page.audioChoices; Layout.fillWidth: true }
            Field { variable: page.vars.freq_var; implicitWidth: 90; visible: page.audioCode === "tone" }
            Label { text: "Hz"; visible: page.audioCode === "tone" }
        }
        Check {
            Layout.leftMargin: 182
            text: qsTr("mgen.burn_in_timecode")
            variable: page.vars.timecode_var
            visible: page.patternCode !== "none"
        }
        Hint { text: page.hint; visible: text !== ""; Layout.fillWidth: true }
    }

    OutputSection {
        box: page.parts.out_row
        Hint { text: qsTr("mgen.mp4_mkv_h_264_mov_prores_webm").trim(); Layout.fillWidth: true }
    }
    RenderButton { page: root.page; text: qsTr("mgen.btn_generate"); iconName: "play" }
    LogView { Layout.fillWidth: true; log: page.log }
}
