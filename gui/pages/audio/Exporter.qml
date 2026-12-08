import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Audio Converter: any sound saved again, in any format, exactly as wanted.
PageView {
    id: root
    subtitle: qsTr("exporter.subtitle")
    readonly property var view: page ? page.parts.view : null
    readonly property var v: view ? view.vars : null
    readonly property var l: view ? view.lists : null
    readonly property var info: page ? page.parts.info_note : null
    readonly property bool lossy: view ? view.lossy : true
    readonly property bool bySize: lossy && v && !!v.limitOn.value
    readonly property bool vbr: v ? v.mode.value === "VBR" && view.hasVbr : false
    readonly property string norm: v ? v.norm.value : ""
    readonly property int labelW: 130

    Section {
        iconName: "files"
        title: qsTr("exporter.section.source")
        FileRow { box: page.parts.src_row; label: qsTr("exporter.input_file"); labelWidth: root.labelW }
        Label {
            text: root.info ? root.info.text : ""
            font.family: Ui.mono
            font.pixelSize: Ui.textSmall
            color: root.info && root.info.tone === "ok" ? Skin.c.accent
                 : root.info && root.info.tone === "bad" ? Skin.c.bad : Skin.c.textDim
            Layout.fillWidth: true
            Layout.leftMargin: root.labelW + Ui.s2
        }
    }

    Section {
        iconName: "file-audio"
        title: qsTr("exporter.section.format")
        FormRow {
            label: qsTr("exporter.format_label"); labelWidth: root.labelW
            Choice { variable: root.v ? root.v.format : null; model: root.l ? root.l.formats : []; implicitWidth: 200 }
            Hint { text: root.view ? root.view.note : ""; font.italic: true; Layout.fillWidth: true }
        }
    }

    Section {
        iconName: "gauge"
        title: qsTr("exporter.section.quality")
        FormRow {
            visible: root.lossy
            enabled: !root.bySize
            opacity: enabled ? 1 : 0.5
            label: qsTr("exporter.mode_label"); labelWidth: root.labelW
            Radio { text: qsTr("exporter.cbr"); value: "CBR"; variable: root.v ? root.v.mode : null }
            Radio { text: qsTr("exporter.vbr"); value: "VBR"; variable: root.v ? root.v.mode : null; enabled: root.view ? root.view.hasVbr : false }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            visible: root.lossy && !root.vbr
            enabled: !root.bySize
            opacity: enabled ? 1 : 0.5
            label: qsTr("exporter.bitrate_label"); labelWidth: root.labelW
            Choice { variable: root.v ? root.v.bitrate : null; model: root.view ? root.view.bitrates : []; implicitWidth: 120 }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            visible: root.lossy && root.vbr
            enabled: !root.bySize
            opacity: enabled ? 1 : 0.5
            label: qsTr("exporter.vbr_quality"); labelWidth: root.labelW
            Slider {
                Layout.preferredWidth: 260
                variable: root.v ? root.v.vbr : null
                from: root.view ? root.view.vbrRange[0] : 0; to: root.view ? root.view.vbrRange[1] : 9; step: 1
            }
            Hint { text: root.view ? root.view.vbrHint : ""; Layout.fillWidth: true }
        }
        FormRow {
            visible: !root.lossy && root.view && root.view.depths.length > 0
            label: qsTr("exporter.bit_depth"); labelWidth: root.labelW
            Choice { variable: root.v ? root.v.depth : null; model: root.view ? root.view.depths : []; implicitWidth: 140 }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            visible: !root.lossy && root.view && root.view.flac
            label: qsTr("exporter.compression"); labelWidth: root.labelW
            Slider {
                Layout.preferredWidth: 260
                variable: root.v ? root.v.comp : null
                from: root.view ? root.view.compRange[0] : 0; to: root.view ? root.view.compRange[1] : 12; step: 1
            }
            Hint { text: qsTr("exporter.compression_hint"); Layout.fillWidth: true }
        }
        Hint { visible: !root.lossy && root.view && !root.view.flac && root.view.depths.length === 0; text: root.view ? root.view.note : "" }
    }

    Section {
        iconName: "audio-waveform"
        title: qsTr("exporter.section.sample")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s4
            RowLayout {
                spacing: Ui.s2
                Label { text: qsTr("exporter.sample_rate") }
                Choice { variable: root.v ? root.v.rate : null; model: root.l ? root.l.rates : []; implicitWidth: 140 }
            }
            RowLayout {
                spacing: Ui.s2
                Label { text: qsTr("exporter.channels") }
                Choice { variable: root.v ? root.v.channels : null; model: root.l ? root.l.channels : []; implicitWidth: 260 }
            }
        }
    }

    Section {
        iconName: "scissors"
        title: qsTr("exporter.section.trim")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s4
            RowLayout {
                spacing: Ui.s2
                Label { text: qsTr("exporter.start_label") }
                Field { variable: root.v ? root.v.start : null; mono: true; implicitWidth: 120 }
                Hint { text: qsTr("exporter.time_hint") }
            }
            RowLayout {
                spacing: Ui.s2
                Label { text: qsTr("exporter.end_label") }
                Field { variable: root.v ? root.v.end : null; mono: true; implicitWidth: 120 }
                Hint { text: qsTr("exporter.blank_hint") }
            }
        }
    }

    Section {
        iconName: "wand-sparkles"
        title: qsTr("exporter.section.effects")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s4
            RowLayout {
                spacing: Ui.s2
                Label { text: qsTr("exporter.fade_in") }
                Field { variable: root.v ? root.v.fadeIn : null; mono: true; implicitWidth: 70 }
                Hint { text: qsTr("exporter.sec") }
            }
            RowLayout {
                spacing: Ui.s2
                Label { text: qsTr("exporter.fade_out") }
                Field { variable: root.v ? root.v.fadeOut : null; mono: true; implicitWidth: 70 }
                Hint { text: qsTr("exporter.sec") }
            }
        }
        FormRow {
            label: qsTr("exporter.volume_adjust"); labelWidth: root.labelW
            Field { variable: root.v ? root.v.volume : null; mono: true; implicitWidth: 70 }
            Hint { text: qsTr("exporter.volume_hint"); Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("exporter.speed"); labelWidth: root.labelW
            Field { variable: root.v ? root.v.speed : null; mono: true; implicitWidth: 70 }
            Hint { text: qsTr("exporter.speed_hint"); Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("exporter.normalize"); labelWidth: root.labelW
            Choice { variable: root.v ? root.v.norm : null; model: root.l ? root.l.norms : []; implicitWidth: 240 }
            Item { Layout.fillWidth: true }
        }
        RowLayout {
            Layout.leftMargin: root.labelW + Ui.s3
            spacing: Ui.s2
            visible: root.l && root.norm !== root.l.norms[0]
            Label { text: qsTr("exporter.target_lufs"); visible: root.l && root.norm === root.l.norms[1] }
            Field { variable: root.v ? root.v.lufs : null; mono: true; implicitWidth: 80; visible: root.l && root.norm === root.l.norms[1] }
            Item { width: Ui.s2 }
            Label { text: qsTr("exporter.true_peak") }
            Field { variable: root.v ? root.v.tp : null; mono: true; implicitWidth: 80 }
            Hint { text: "dBTP" }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s4
            Check { text: qsTr("exporter.strip_silence"); variable: root.v ? root.v.stripSilence : null }
            Check { text: qsTr("exporter.replay_gain"); variable: root.v ? root.v.replayGain : null }
        }
    }

    Section {
        iconName: "hard-drive"
        title: qsTr("exporter.section.size")
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            enabled: root.lossy
            opacity: enabled ? 1 : 0.5
            Check { text: qsTr("exporter.target_max_size"); variable: root.v ? root.v.limitOn : null }
            Field { variable: root.v ? root.v.size : null; mono: true; implicitWidth: 90; enabled: root.bySize }
            Choice { variable: root.v ? root.v.unit : null; model: root.l ? root.l.units : []; implicitWidth: 90; enabled: root.bySize }
            Hint { text: qsTr("exporter.auto_calc_hint"); Layout.fillWidth: true }
        }
    }

    Section {
        iconName: "tags"
        title: qsTr("exporter.section.metadata")
        GridLayout {
            id: tagGrid
            Layout.fillWidth: true
            columns: root.width > 900 ? 3 : 2
            columnSpacing: Ui.s3
            rowSpacing: Ui.s2
            Repeater {
                model: root.l ? root.l.tags : []
                delegate: ColumnLayout {
                    required property var modelData
                    Layout.fillWidth: true
                    spacing: 2
                    Hint { text: modelData.label }
                    Field { variable: root.v ? root.v[modelData.key] : null; Layout.fillWidth: true }
                }
            }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s4
            Check { text: qsTr("exporter.strip_all_meta"); variable: root.v ? root.v.stripMeta : null }
            Check { text: qsTr("exporter.strip_art"); variable: root.v ? root.v.stripArt : null }
            Check { text: qsTr("exporter.copy_meta"); variable: root.v ? root.v.copyMeta : null }
        }
    }

    Section {
        iconName: "file-output"
        title: qsTr("exporter.section.output")
        OutputRow { box: page.parts.out_row; label: qsTr("exporter.save_as"); labelWidth: root.labelW }
        Check { text: qsTr("exporter.open_folder"); variable: page.vars.open_folder_var }
    }
    RenderButton { page: root.page; text: qsTr("exporter.export_btn"); iconName: "save" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 8 }
}
