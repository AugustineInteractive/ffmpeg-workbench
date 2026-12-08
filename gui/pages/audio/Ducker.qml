import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Music Ducker: the music dips by itself whenever someone speaks.
PageView {
    id: root
    subtitle: qsTr("ducker.desc_header")

    Section {
        iconName: "files"
        title: qsTr("common.files")
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video"); labelWidth: 190 }
        FileRow { box: page.parts.music_row; label: qsTr("ducker.lbl_bg_music"); labelWidth: 190 }
        FormRow {
            label: qsTr("common.preset")
            labelWidth: 190
            Choice { variable: page.vars._preset_var; model: page.presetChoices; Layout.fillWidth: true }
            Button { text: qsTr("ducker.btn_apply_preset"); onClicked: page.applyPreset() }
        }
    }

    Section {
        iconName: "arrow-down-wide-narrow"
        title: qsTr("ducker.sect_duck_settings")
        GridLayout {
            Layout.fillWidth: true
            columns: root.width > 900 ? 2 : 1
            columnSpacing: Ui.s5
            rowSpacing: Ui.s3
            ColumnLayout {
                spacing: 0
                Layout.fillWidth: true
                Slider { Layout.fillWidth: true; label: qsTr("ducker.lbl_music_volume"); variable: page.vars._music_vol; from: 0; to: 1.5; step: 0.05 }
                Hint { text: qsTr("ducker.desc_music_volume") }
            }
            ColumnLayout {
                spacing: 0
                Layout.fillWidth: true
                Slider { Layout.fillWidth: true; label: qsTr("ducker.lbl_sensitivity"); variable: page.vars._threshold; from: 0.001; to: 0.1; step: 0.001; decimals: 3 }
                Hint { text: qsTr("ducker.desc_sensitivity") }
            }
            ColumnLayout {
                spacing: 0
                Layout.fillWidth: true
                Slider { Layout.fillWidth: true; label: qsTr("ducker.lbl_duck_intensity"); variable: page.vars._ratio; from: 2; to: 20; step: 1; suffix: ":1" }
                Hint { text: qsTr("ducker.desc_duck_intensity") }
            }
            ColumnLayout {
                spacing: Ui.s1
                Layout.fillWidth: true
                RowLayout {
                    spacing: Ui.s2
                    Label { text: qsTr("ducker.lbl_attack_ms") }
                    Field { variable: page.vars._attack; mono: true; implicitWidth: 70 }
                    Item { width: Ui.s2 }
                    Label { text: qsTr("ducker.lbl_release_ms") }
                    Field { variable: page.vars._release; mono: true; implicitWidth: 70 }
                }
                Hint { text: qsTr("ducker.desc_attack_release"); Layout.fillWidth: true }
            }
        }
    }

    Section {
        iconName: "music"
        title: qsTr("ducker.music")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s4
            Check { text: qsTr("ducker.opt_loop_music"); variable: page.vars._loop_music }
            Check { text: qsTr("ducker.opt_normalize"); variable: page.vars._normalize }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s3
            RowLayout {
                spacing: Ui.s2
                Label { text: qsTr("ducker.music_starts_at") }
                MomentField { moment: page.parts.timing.startAt }
            }
            RowLayout {
                spacing: Ui.s2
                Label { text: qsTr("ducker.fade_in") }
                Field { variable: page.parts.timing.fadeIn; mono: true; implicitWidth: 70 }
            }
            RowLayout {
                spacing: Ui.s2
                Label { text: qsTr("ducker.fade_out") }
                Field { variable: page.parts.timing.fadeOut; mono: true; implicitWidth: 70 }
            }
        }
        Hint { text: qsTr("ducker.fades_hint"); Layout.fillWidth: true }
    }

    Section {
        iconName: "file-output"
        title: qsTr("section.output")
        OutputRow { box: page.parts.out_row; labelWidth: 190 }
    }
    RenderButton { page: root.page; text: qsTr("ducker.btn_duck_render"); iconName: "arrow-down-wide-narrow" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 6 }
}
