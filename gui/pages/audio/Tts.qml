import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// TTS Voice-Over: a script spoken by a neural or offline voice, alone or on a video.
PageView {
    id: root
    subtitle: qsTr("tts.subtitle")
    readonly property var eng: page ? page.parts.engine : null
    readonly property var vp: page ? page.parts.voice : null
    readonly property var vv: vp ? vp.vars : null
    readonly property var w: page ? page.parts.where.vars : null
    readonly property var wl: page ? page.parts.where.lists : null
    readonly property bool onVideo: w ? w.mode.value === "video" : false
    readonly property var script: page ? page.parts.script : null
    readonly property var player: page ? page.parts.player : null
    readonly property var status: page ? page.parts.status : null

    // the voice engines this computer has
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: engRow.implicitHeight + Ui.s3 * 2
        radius: Ui.radius
        color: Skin.c.card
        border.color: root.eng && root.eng.missing ? Skin.c.bad : Skin.c.line
        RowLayout {
            id: engRow
            anchors.fill: parent
            anchors.margins: Ui.s3
            spacing: Ui.s3
            Icon { name: root.eng && root.eng.missing ? "triangle-alert" : "speech"; size: 18; color: root.eng && root.eng.missing ? Skin.c.bad : Skin.c.accent }
            Label { text: qsTr("tts.voice_engine"); visible: root.eng && !root.eng.missing }
            Choice {
                visible: root.eng && !root.eng.missing
                variable: root.eng ? root.eng.engineVar : null
                model: root.eng ? root.eng.choices : []
                implicitWidth: 320
            }
            Hint { text: root.eng ? root.eng.note : ""; Layout.fillWidth: true }
        }
    }

    Section {
        iconName: "file-text"
        title: qsTr("tts.script_section")
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { text: qsTr("tts.load_file_button"); iconName: "folder-open"; small: true; onClicked: root.script.load() }
            Button { text: qsTr("tts.clear_button"); iconName: "eraser"; small: true; onClicked: root.script.clear() }
            Button { text: qsTr("tts.paste_button"); iconName: "clipboard-paste"; small: true; onClicked: area.paste() }
            Item { Layout.fillWidth: true }
            Hint { text: root.script ? root.script.counts : "" }
        }
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 190
            radius: Ui.radiusSmall
            color: Skin.c.field
            border.width: area.activeFocus ? 2 : 1
            border.color: area.activeFocus ? Skin.c.focus : Skin.c.line
            B.ScrollView {
                anchors.fill: parent
                anchors.margins: 2
                B.TextArea {
                    id: area
                    text: root.script ? root.script.content : ""
                    onTextChanged: if (root.script && root.script.content !== text) root.script.content = text
                    placeholderText: root.script ? root.script.placeholder : ""
                    placeholderTextColor: Skin.c.textDim
                    color: Skin.c.fieldText
                    font.family: Ui.mono
                    font.pixelSize: Ui.text
                    wrapMode: TextEdit.Wrap
                    selectByMouse: true
                    selectionColor: Skin.c.accent
                    selectedTextColor: Skin.c.textOnAccent
                    background: null
                    padding: Ui.s2
                }
            }
        }
    }

    Section {
        iconName: "mic-vocal"
        title: qsTr("tts.voice_section")
        FormRow {
            label: qsTr("tts.voice_label"); labelWidth: 130
            Choice { variable: root.vv ? root.vv.name : null; model: root.vp ? root.vp.names : []; implicitWidth: 260 }
            Hint { text: root.vp ? root.vp.description : ""; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("common.preset"); labelWidth: 130
            Choice { variable: root.vv ? root.vv.preset : null; model: root.vp ? root.vp.presets : []; implicitWidth: 260 }
            Hint { text: qsTr("tts.quick_style_presets_apply_rate_pitch_volume_toge"); Layout.fillWidth: true }
        }
        GridLayout {
            Layout.fillWidth: true
            columns: root.width > 900 ? 3 : 1
            columnSpacing: Ui.s5
            Slider { Layout.fillWidth: true; label: qsTr("tts.speed_label"); variable: root.vv ? root.vv.rate : null; from: -50; to: 100; step: 1; suffix: "%" }
            Slider { Layout.fillWidth: true; label: qsTr("tts.pitch_label"); variable: root.vv ? root.vv.pitch : null; from: -20; to: 20; step: 1; suffix: " Hz" }
            Slider { Layout.fillWidth: true; label: qsTr("tts.volume_offset_label"); variable: root.vv ? root.vv.vol : null; from: -50; to: 50; step: 1; suffix: "%" }
        }
        Hint { text: root.vp ? root.vp.pitchNote : ""; Layout.fillWidth: true }
    }

    Section {
        iconName: "headphones"
        title: qsTr("tts.output_mode_section")
        RowLayout {
            spacing: Ui.s4
            Radio { text: qsTr("tts.standalone_option"); value: "standalone"; variable: root.w ? root.w.mode : null }
            Radio { text: qsTr("tts.burn_into_video_option"); value: "video"; variable: root.w ? root.w.mode : null }
        }
        FormRow {
            label: qsTr("tts.audio_format_label"); labelWidth: 130
            enabled: !root.onVideo
            opacity: enabled ? 1 : 0.5
            Choice { variable: root.w ? root.w.format : null; model: root.wl ? root.wl.formats : []; implicitWidth: 200 }
            Item { Layout.fillWidth: true }
        }
        OutputRow { box: page.parts.out_row; labelWidth: 130 }
    }

    Section {
        visible: root.onVideo
        iconName: "clapperboard"
        title: qsTr("tts.video_section")
        FileRow { box: page.parts.video_row; label: qsTr("tts.source_video_label"); labelWidth: 130 }
        FormRow {
            label: qsTr("tts.insert_at_label"); labelWidth: 130
            MomentField { moment: page.parts.where.insertAt }
            Hint { text: qsTr("tts.insert_hint"); Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("tts.audio_mode_label"); labelWidth: 130
            Flow {
                Layout.fillWidth: true
                spacing: Ui.s3
                Radio { text: qsTr("tts.mix_option"); value: "mix"; variable: root.w ? root.w.mixMode : null }
                Radio { text: qsTr("tts.replace_option"); value: "replace"; variable: root.w ? root.w.mixMode : null }
                Radio { text: qsTr("tts.duck_option"); value: "duck"; variable: root.w ? root.w.mixMode : null }
            }
        }
        FormRow {
            label: qsTr("tts.orig_vol_label"); labelWidth: 130
            enabled: root.w ? root.w.mixMode.value !== "replace" : true
            opacity: enabled ? 1 : 0.5
            Slider { Layout.preferredWidth: 260; variable: root.w ? root.w.origVol : null; from: 0; to: 1; step: 0.05 }
            Hint {
                text: root.w && root.w.mixMode.value === "duck" ? qsTr("tts.duck_level_hint") : qsTr("tts.original_video_audio_when_mixing")
                Layout.fillWidth: true
            }
        }
        FormRow {
            label: qsTr("tts.video_output"); labelWidth: 130
            Choice { variable: root.w ? root.w.videoOut : null; model: root.wl ? root.wl.videoOuts : []; implicitWidth: 340 }
            Item { Layout.fillWidth: true }
        }
    }

    Section {
        iconName: "wrench"
        title: qsTr("tts.extra_options_section")
        Check { text: qsTr("tts.export_srt_subtitle_file_alongside_output"); variable: root.w ? root.w.srt : null; Layout.fillWidth: true }
        Check { text: qsTr("tts.auto_normalise_tts_audio_to_16_lufs_broadcast_st"); variable: root.w ? root.w.normalise : null; Layout.fillWidth: true }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Label { text: qsTr("tts.silence_padding") }
            Label { text: qsTr("tts.before"); dim: true }
            Field { variable: root.w ? root.w.padBefore : null; mono: true; implicitWidth: 64 }
            Label { text: qsTr("tts.after"); dim: true }
            Field { variable: root.w ? root.w.padAfter : null; mono: true; implicitWidth: 64 }
            Label { text: "s"; dim: true }
            Hint { text: qsTr("tts.adds_silence_before_after_speech_in_the_output_f"); Layout.fillWidth: true }
        }
    }

    // try the voice, and hear the speech in the page
    Section {
        iconName: "play"
        title: qsTr("tts.preview_player_section")
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { text: qsTr("tts.generate_preview_button"); iconName: "audio-lines"; onClicked: page.generatePreview() }
            Button { text: qsTr("tts.voice_sample"); iconName: "mic"; onClicked: page.voiceSample() }
            Item { width: Ui.s3 }
            Button {
                iconName: root.player && root.player.playing ? "square" : "play"
                text: root.player && root.player.playing ? qsTr("tts.stop_button") : qsTr("tts.play_button")
                enabled: root.player ? root.player.ready : false
                onClicked: root.player.playing ? root.player.stop() : root.player.play()
            }
            Text { text: root.player ? root.player.clock : ""; color: Skin.c.accent; font.family: Ui.mono; font.pixelSize: Ui.text }
            Hint { text: root.player ? root.player.fileName : ""; Layout.fillWidth: true; elide: Text.ElideMiddle; wrapMode: Text.NoWrap }
        }
        Label {
            visible: text !== ""
            text: root.status ? root.status.text : ""
            color: root.status && root.status.tone === "bad" ? Skin.c.bad : root.status && root.status.tone === "ok" ? Skin.c.ok : Skin.c.accent
            Layout.fillWidth: true
        }
    }

    RenderButton { page: root.page; text: qsTr("tts.generate_export_button"); iconName: "speech" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
