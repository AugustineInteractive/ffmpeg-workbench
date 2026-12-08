import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Screen Recorder: Stop always at the top; Simple mode's three big buttons, or
// Advanced mode's boxes (what to record, picture, sound, hotkey, file, auto-stop).
PageView {
    id: root
    subtitle: qsTr("screen_recorder.subtitle")
    readonly property var rec: page.parts.rec
    readonly property var src: page.parts.sources
    readonly property var vid: page.parts.video
    readonly property var aud: page.parts.audio
    readonly property bool wayland: page.waylandNote !== ""
    readonly property bool wide: width > 860

    // pickers and the countdown, on the screen itself
    AreaPicker { id: areaPicker; property string purpose: ""; onPicked: function(x, y, w, h) { page.areaPicked(purpose, x, y, w, h) } }
    WindowPicker { id: windowPicker; property string purpose: ""; onClickedAt: function(x, y) { page.windowClicked(purpose, x, y) } }
    CountdownBubble { rec: root.rec }
    Connections {
        target: page
        function onPickWanted(what, purpose) {
            if (what === "area") { areaPicker.purpose = purpose; areaPicker.begin() }
            else { windowPicker.purpose = purpose; windowPicker.begin() }
        }
        function onWindowWanted(what) {
            var w = root.Window.window
            if (!w) return
            if (what === "hide") w.showMinimized()
            else { w.showNormal(); w.raise(); w.requestActivate() }
        }
    }

    // Stop, where it can always be seen, and what happens before recording
    Section {
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s4
            Button {
                kind: root.rec.canStop ? "danger" : "normal"
                iconName: "square"
                text: root.rec.isRecording ? root.rec.stopText : qsTr("screen_recorder.stop_recording")
                enabled: root.rec.canStop
                implicitHeight: 44
                Layout.preferredWidth: 260
                onClicked: page.stop()
            }
            Flow {
                Layout.fillWidth: true
                spacing: Ui.s4
                Row {
                    spacing: Ui.s2
                    Label { height: Ui.control; text: qsTr("screen_recorder.count_down") }
                    Field { variable: page.parts.before.vars.countdown; implicitWidth: 64; mono: true }
                    Label { height: Ui.control; text: "s"; dim: true }
                }
                Check {
                    height: Ui.control
                    text: qsTr("screen_recorder.hide_this_window")
                    variable: page.parts.before.vars.hide
                    B.ToolTip.text: qsTr("screen_recorder.hide_this_window_tip")
                    B.ToolTip.visible: hovered
                    B.ToolTip.delay: 600
                }
            }
        }
    }

    // Simple / Advanced
    Rectangle {
        Layout.alignment: Qt.AlignHCenter
        implicitWidth: tabs.implicitWidth + 8
        implicitHeight: tabs.implicitHeight + 8
        radius: Ui.radius
        color: Skin.c.card
        border.color: Skin.c.line
        Row {
            id: tabs
            anchors.centerIn: parent
            spacing: 4
            Button { text: qsTr("screen_recorder.simple"); iconName: "zap"; kind: page.tab === 0 ? "primary" : "ghost"; onClicked: page.tab = 0 }
            Button { text: qsTr("screen_recorder.advanced"); iconName: "sliders-horizontal"; kind: page.tab === 1 ? "primary" : "ghost"; onClicked: page.tab = 1 }
        }
    }

    // ── Simple ────────────────────────────────────────────────────────────
    Section {
        visible: page.tab === 0
        ColumnLayout {
            Layout.fillWidth: true
            spacing: Ui.s3
            Label {
                Layout.alignment: Qt.AlignHCenter
                text: qsTr("screen_recorder.instant_screen_capture_with_sensible_defaults")
                dim: true
                font.italic: true
                font.pixelSize: Ui.textLarge
            }
            Button {
                Layout.preferredWidth: 420
                Layout.alignment: Qt.AlignHCenter
                implicitHeight: 52
                kind: "danger"
                iconName: "circle-dot"
                text: qsTr("screen_recorder.quick_record_full_screen")
                enabled: !root.rec.busy
                onClicked: page.start_express()
            }
            Button {
                Layout.preferredWidth: 420
                Layout.alignment: Qt.AlignHCenter
                implicitHeight: 44
                iconName: "scan"
                text: qsTr("screen_recorder.record_a_specific_area")
                enabled: !root.rec.busy
                onClicked: page.start_express_area()
            }
            Button {
                Layout.preferredWidth: 420
                Layout.alignment: Qt.AlignHCenter
                implicitHeight: 44
                iconName: "app-window"
                text: qsTr("screen_recorder.record_a_specific_window")
                enabled: !root.rec.busy
                onClicked: page.start_express_window()
            }
            Hint { Layout.alignment: Qt.AlignHCenter; text: qsTr("screen_recorder.30fps_x264_ultrafast_output_saved_to_desktop") }
        }
    }

    // ── Advanced ──────────────────────────────────────────────────────────
    Section {
        visible: page.tab === 1
        iconName: "monitor"
        title: qsTr("screen_recorder.capture_source_section")
        Row {
            spacing: Ui.s5
            Radio { text: qsTr("screen_recorder.full_screen_region"); variable: root.src.vars.mode; value: "desktop" }
            Radio { text: qsTr("screen_recorder.specific_window"); variable: root.src.vars.mode; value: "window" }
        }
        RowLayout {
            visible: root.src.vars.mode.value === "desktop"
            enabled: !root.wayland
            spacing: Ui.s3
            Button { text: qsTr("screen_recorder.select_area"); iconName: "scan"; onClicked: root.src.pick_area() }
            Label { text: root.src.regionText; font.family: Ui.mono; color: root.src.hasRegion ? Skin.c.ok : Skin.c.textDim }
            Button { text: qsTr("snapshot.reset"); kind: "ghost"; small: true; visible: root.src.hasRegion; onClicked: root.src.reset_area() }
        }
        Flow {
            Layout.fillWidth: true
            visible: root.src.vars.mode.value === "window"
            enabled: !root.wayland
            spacing: Ui.s3
            Button { text: qsTr("screen_recorder.click_a_window"); iconName: "app-window"; onClicked: root.src.pick_window() }
            Label { height: Ui.control; text: qsTr("screen_recorder.or_type_title"); dim: true }
            Field { variable: root.src.vars.window_title; implicitWidth: 260 }
            Label { height: Ui.control; text: root.src.windowText; color: Skin.c.ok; font.family: Ui.mono }
        }
        Hint { Layout.fillWidth: true; visible: root.wayland; text: page.waylandNote }
    }

    Section {
        visible: page.tab === 1
        iconName: "video"
        title: qsTr("screen_recorder.video_section")
        GridLayout {
            Layout.fillWidth: true
            columns: root.wide ? 4 : 2
            columnSpacing: Ui.s3
            rowSpacing: Ui.s3
            Label { text: qsTr("common.codec") }
            Choice { Layout.fillWidth: true; variable: root.vid.codecBox.text; model: root.vid.codecBox.labels; enabled: !root.wayland }
            Label { text: qsTr("screen_recorder.framerate") }
            Choice { variable: root.vid.vars.fps; model: root.vid.fpsChoices }
            Label { text: qsTr("codec.lbl_pixel_format") }
            Choice { Layout.fillWidth: true; variable: root.vid.chromaBox.text; model: root.vid.chromaBox.labels; enabled: !root.wayland }
            Label { text: qsTr("screen_recorder.encoder_preset") }
            Choice { variable: root.vid.vars.preset; model: root.vid.presetChoices; enabled: !root.wayland }
        }
        Slider {
            Layout.fillWidth: true
            enabled: !root.wayland
            label: qsTr("codec.lbl_crf_quality") + "  " + qsTr("screen_recorder.lower_better_18_lossless")
            variable: root.vid.vars.crf; from: 0; to: 51; step: 1
        }
    }

    Section {
        visible: page.tab === 1
        iconName: "audio-lines"
        title: qsTr("screen_recorder.audio_sources_section")
        GridLayout {
            Layout.fillWidth: true
            columns: root.wide ? 4 : 2
            columnSpacing: Ui.s3
            rowSpacing: Ui.s3
            Label { text: qsTr("screen_recorder.source_1") }
            Choice { Layout.fillWidth: true; variable: root.aud.vars.src1; model: root.aud.devices }
            Label { text: qsTr("screen_recorder.source_2") }
            Choice { Layout.fillWidth: true; variable: root.aud.vars.src2; model: root.aud.devices }
            Label { text: qsTr("codec.lbl_audio") }
            Choice { variable: root.aud.vars.acodec; model: root.aud.codecChoices; enabled: !root.wayland }
            Label { text: qsTr("screen_recorder.container") }
            Choice { variable: root.aud.vars.container; model: root.aud.containerChoices }
        }
        Check { text: qsTr("screen_recorder.capture_mouse_cursor"); variable: root.aud.vars.cursor }
    }

    Section {
        visible: page.tab === 1
        iconName: "keyboard"
        title: qsTr("screen_recorder.hotkey_section")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s4
            Check {
                height: Ui.control
                text: qsTr("screen_recorder.enable_global_start_stop_hotkey")
                variable: page.parts.hotkey.vars.enabled
                onToggled: page.parts.hotkey.toggled()
            }
            Row {
                spacing: Ui.s2
                Label { height: Ui.control; text: qsTr("screen_recorder.hotkey") }
                Choice { variable: page.parts.hotkey.vars.key; model: page.parts.hotkey.keyChoices }
            }
            Label {
                height: Ui.control
                text: page.parts.hotkey.status
                color: page.parts.hotkey.active ? Skin.c.ok : Skin.c.textDim
            }
        }
    }

    Section {
        visible: page.tab === 1
        iconName: "folder"
        title: qsTr("screen_recorder.output_path_section")
        FileRow { box: page.parts.output.folderBox; label: qsTr("screen_recorder.folder") }
        FormRow {
            label: qsTr("screen_recorder.filename")
            labelWidth: 150
            Field { variable: page.parts.output.vars.template; Layout.fillWidth: true; mono: true }
        }
        Hint { text: qsTr("screen_recorder.tokens_date_time_counter") }
    }

    Section {
        visible: page.tab === 1
        iconName: "timer"
        title: qsTr("screen_recorder.auto_stop_section")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s3
            Check { id: autoOn; height: Ui.control; text: qsTr("screen_recorder.auto_stop_recording_after"); variable: page.parts.autostop.vars.on }
            Repeater {
                model: [["HH", "hh"], ["MM", "mm"], ["SS", "ss"]]
                delegate: Row {
                    required property var modelData
                    spacing: Ui.s1
                    enabled: autoOn.checked
                    opacity: enabled ? 1 : 0.5
                    Label { height: Ui.control; text: parent.modelData[0]; dim: true }
                    Field { variable: page.parts.autostop.vars[parent.modelData[1]]; implicitWidth: 52; mono: true; horizontalAlignment: TextInput.AlignHCenter }
                }
            }
            Hint { height: Ui.control; verticalAlignment: Text.AlignVCenter; text: qsTr("screen_recorder.00_05_00_5_minutes") }
        }
    }

    Button {
        visible: page.tab === 1
        Layout.alignment: Qt.AlignHCenter
        Layout.preferredWidth: 360
        implicitHeight: 48
        kind: "danger"
        iconName: "circle-dot"
        text: root.rec.busy ? qsTr("screen_recorder.recording") : qsTr("screen_recorder.start_studio_recording")
        enabled: !root.rec.busy
        onClicked: page.render()
    }

    LogView { Layout.fillWidth: true; log: page.log; lines: 7 }
}
