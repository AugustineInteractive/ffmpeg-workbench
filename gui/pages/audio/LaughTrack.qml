import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Laugh Track Remover: canned laughter out, by FFmpeg's filters or AI separation.
PageView {
    id: root
    subtitle: qsTr("laugh_track.subtitle")
    readonly property bool ai: page ? page.vars._engine_var.value === "ai" : false
    readonly property var ae: page ? page.parts._ai : null
    readonly property var c: page ? page.parts._classic.vars : null
    readonly property var note: page ? page.parts.source_note : null

    Section {
        iconName: "files"
        title: qsTr("common.files")
        FileRow { box: page.parts.src_row; label: qsTr("common.source_file") }
        Hint {
            text: root.note ? root.note.text : ""
            visible: text !== ""
            font.family: Ui.mono
            Layout.leftMargin: 150 + Ui.s2
        }
        FormRow {
            label: qsTr("laugh_track.engine_section")
            labelWidth: 150
            Radio { text: qsTr("laugh_track.ffmpeg_option"); value: "ffmpeg"; variable: page.vars._engine_var }
            Radio { text: qsTr("laugh_track.ai_stem_option"); value: "ai"; variable: page.vars._engine_var }
            Item { Layout.fillWidth: true }
        }
    }

    // the AI engine: ready, or how to install it
    Section {
        visible: root.ai
        iconName: "sparkles"
        title: qsTr("laugh_track.ai_experimental_option")
        RowLayout {
            spacing: Ui.s2
            Icon {
                name: root.ae && root.ae.ready ? "circle-check" : "triangle-alert"
                size: 18
                color: root.ae && root.ae.ready ? Skin.c.ok : Skin.c.bad
            }
            Label { text: root.ae ? root.ae.status : ""; font.weight: Font.DemiBold }
        }
        FormRow {
            visible: root.ae && root.ae.ready
            label: qsTr("common.model")
            labelWidth: 150
            Field { variable: root.ae ? root.ae.modelVar : null; mono: true; Layout.fillWidth: true }
            Hint { text: qsTr("laugh_track.requires_internet_on_first_run") }
        }
        Rectangle {
            visible: root.ae && !root.ae.ready
            Layout.fillWidth: true
            implicitHeight: notes.implicitHeight + Ui.s3 * 2
            radius: Ui.radiusSmall
            color: Skin.c.console
            border.color: Skin.c.line
            B.TextArea {
                id: notes
                anchors.fill: parent
                anchors.margins: Ui.s2
                readOnly: true
                selectByMouse: true
                wrapMode: TextEdit.Wrap
                text: root.ae ? root.ae.notes : ""
                color: Skin.c.consoleText
                font.family: Ui.mono
                font.pixelSize: Ui.textSmall
                background: null
            }
        }
        Button {
            visible: root.ae && !root.ae.ready
            text: qsTr("laugh_track.i_have_installed_the_tools_check_again")
            iconName: "refresh-cw"
            onClicked: root.ae.check()
        }
    }

    // the FFmpeg engine: four steps that stack
    ColumnLayout {
        visible: !root.ai
        Layout.fillWidth: true
        spacing: Ui.s3
        Hint { text: qsTr("laugh_track.ffmpeg_tools_enable_one_or_more_they_stack"); Layout.fillWidth: true }
        Stage {
            title: qsTr("laugh_track.spectral_section")
            iconName: "audio-waveform"
            on: root.c ? root.c.profile : null
            hint: qsTr("laugh_track.sample_hint")
            RowLayout {
                spacing: Ui.s2
                Label { text: qsTr("laugh_track.laugh_sample_start_label") }
                Field { variable: root.c ? root.c.sampleStart : null; mono: true; implicitWidth: 100 }
                Label { text: qsTr("laugh_track.laugh_sample_end_label") }
                Field { variable: root.c ? root.c.sampleEnd : null; mono: true; implicitWidth: 100 }
            }
            GridLayout {
                Layout.fillWidth: true
                columns: root.width > 900 ? 2 : 1
                columnSpacing: Ui.s5
                Slider { Layout.fillWidth: true; label: qsTr("laugh_track.reduction_strength_label"); variable: root.c ? root.c.reduction : null; from: 6; to: 50; step: 1 }
                Slider { Layout.fillWidth: true; label: qsTr("laugh_track.noise_floor"); variable: root.c ? root.c.noiseFloor : null; from: -60; to: -10; step: 1 }
            }
        }
        Stage {
            title: qsTr("laugh_track.center_channel_section")
            iconName: "align-center-vertical"
            on: root.c ? root.c.centre : null
            Slider { Layout.fillWidth: true; Layout.maximumWidth: 440; label: qsTr("laugh_track.center_strength_label"); variable: root.c ? root.c.centreMix : null; from: 0.5; to: 1.0; step: 0.05 }
            Check { text: qsTr("laugh_track.aggressive_checkbox"); variable: root.c ? root.c.centreOnly : null }
        }
        Stage {
            title: qsTr("laugh_track.frequency_section")
            iconName: "sliders-vertical"
            on: root.c ? root.c.eq : null
            RowLayout {
                spacing: Ui.s2
                Label { text: qsTr("laugh_track.low_cut_label") }
                Field { variable: root.c ? root.c.eqLow : null; mono: true; implicitWidth: 90 }
                Item { width: Ui.s2 }
                Label { text: qsTr("laugh_track.high_cut_label") }
                Field { variable: root.c ? root.c.eqHigh : null; mono: true; implicitWidth: 90 }
            }
            Slider { Layout.fillWidth: true; Layout.maximumWidth: 440; label: qsTr("laugh_track.cut_depth_label"); variable: root.c ? root.c.eqDepth : null; from: 2; to: 24; step: 1 }
        }
        Stage {
            title: qsTr("laugh_track.smart_gate_section")
            iconName: "door-open"
            on: root.c ? root.c.gate : null
            GridLayout {
                Layout.fillWidth: true
                columns: root.width > 900 ? 2 : 1
                columnSpacing: Ui.s5
                Slider { Layout.fillWidth: true; label: qsTr("laugh_track.gate_threshold_label"); variable: root.c ? root.c.gateThreshold : null; from: -40; to: -6; step: 1 }
                Slider { Layout.fillWidth: true; label: qsTr("laugh_track.compression_ratio_label"); variable: root.c ? root.c.gateRatio : null; from: 2; to: 20; step: 0.5 }
            }
        }
        Section {
            RowLayout {
                Layout.fillWidth: true
                spacing: Ui.s2
                Check { id: only; text: qsTr("laugh_track.only_between"); variable: root.c ? root.c.spanOn : null }
                SpanFields { span: page.parts._classic.part; enabled: only.checked; opacity: enabled ? 1 : 0.5 }
            }
            Hint { text: qsTr("laugh_track.span_hint"); Layout.fillWidth: true }
        }
    }

    Section {
        iconName: "file-output"
        title: qsTr("section.output")
        OutputRow { box: page.parts.out_row }
        RowLayout {
            spacing: Ui.s4
            Radio { text: qsTr("laugh_track.video_option"); value: "video"; variable: page.vars._export_mode }
            Radio { text: qsTr("laugh_track.audio_option"); value: "audio"; variable: page.vars._export_mode }
        }
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: Ui.s2
        RenderButton { page: root.page; text: qsTr("laugh_track.remove_button"); iconName: "laugh"; Layout.fillWidth: false }
        Button {
            text: qsTr("laugh_track.preview_button")
            iconName: "headphones"
            enabled: !root.ai
            onClicked: page.preview()
        }
        Item { Layout.fillWidth: true }
    }
    LogView { Layout.fillWidth: true; log: page.log; lines: 6 }
}
