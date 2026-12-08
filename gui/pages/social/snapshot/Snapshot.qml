import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// Snapshot: any frame of a video saved as a picture, stepped to exactly, with
// the picture as it will be saved beside the frame as it is in the video.
PageView {
    id: root
    subtitle: qsTr("toolinfo.snapshot")
    readonly property var pic: page.parts.picture
    readonly property bool wide: width > 860

    function toneColour(tone) {
        return tone === "ok" ? Skin.c.ok : tone === "bad" ? Skin.c.bad
             : tone === "warn" ? Skin.c.warn : Skin.c.textDim
    }
    // , and . step a frame; with Shift (< and > on most keyboards) a second.
    // A text box keeps them (they never get here from one).
    Keys.onPressed: function(event) {
        var frames = 0, seconds = 0
        var shift = (event.modifiers & Qt.ShiftModifier) !== 0
        if (event.key === Qt.Key_Comma) { if (shift) seconds = -1; else frames = -1 }
        else if (event.key === Qt.Key_Period) { if (shift) seconds = 1; else frames = 1 }
        else if (event.key === Qt.Key_Less) seconds = -1
        else if (event.key === Qt.Key_Greater) seconds = 1
        else return
        page.step(frames, seconds)
        event.accepted = true
    }
    Connections {
        target: page
        function onFileLoaded() { pos.slider.forceActiveFocus() }
    }

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        Hint {
            Layout.fillWidth: true
            visible: text !== ""
            text: page.texts.info
            color: root.toneColour(page.tones.info)
            font.family: Ui.mono
        }
    }

    // the frame in the video, and the picture as it will be saved
    GridLayout {
        Layout.fillWidth: true
        columns: root.wide ? 2 : 1
        columnSpacing: Ui.s4
        rowSpacing: Ui.s3
        ColumnLayout {
            spacing: Ui.s1
            Layout.fillWidth: true
            Layout.preferredWidth: 100
            Label { text: qsTr("snapshot.in_the_video"); dim: true; font.weight: Font.DemiBold; font.pixelSize: Ui.textSmall }
            Preview {
                Layout.fillWidth: true
                Layout.preferredHeight: width * 9 / 16
                preview: page.parts.view_frame
                controls: false
                TapHandler { onTapped: pos.slider.forceActiveFocus() }
            }
        }
        ColumnLayout {
            spacing: Ui.s1
            Layout.fillWidth: true
            Layout.preferredWidth: 100
            Label { text: qsTr("snapshot.your_screenshot"); dim: true; font.weight: Font.DemiBold; font.pixelSize: Ui.textSmall }
            // drawn on the page's colour with an edge, so its real shape shows
            Item {
                id: shotBox
                Layout.fillWidth: true
                Layout.preferredHeight: width * 9 / 16
                readonly property real k: Math.min(width / Math.max(0.01, page.shotAspect), height)
                Rectangle {
                    anchors.centerIn: parent
                    width: shotBox.k * page.shotAspect + 2
                    height: shotBox.k + 2
                    color: "transparent"
                    border.color: Skin.c.lineStrong
                    radius: 2
                    FrameView {
                        anchors.fill: parent
                        anchors.margins: 1
                        preview: page.parts.view_shot
                    }
                }
                TapHandler { onTapped: pos.slider.forceActiveFocus() }
            }
        }
    }

    // where in the video
    ColumnLayout {
        Layout.fillWidth: true
        spacing: Ui.s2
        Slider {
            id: pos
            Layout.fillWidth: true
            variable: page.vars.pos_var
            from: 0
            to: Math.max(0.001, page.lastTime)
            step: 1 / Math.max(1, page.rate)
            enabled: page.loaded
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Repeater {
                model: [
                    { icon: "chevrons-left", frames: 0, seconds: -1, tip: "snapshot.tip.second_back" },
                    { icon: "chevron-left", frames: -1, seconds: 0, tip: "snapshot.tip.frame_back" },
                    { icon: "chevron-right", frames: 1, seconds: 0, tip: "snapshot.tip.frame_on" },
                    { icon: "chevrons-right", frames: 0, seconds: 1, tip: "snapshot.tip.second_on" }
                ]
                delegate: Button {
                    required property var modelData
                    iconName: modelData.icon
                    enabled: page.loaded
                    B.ToolTip.text: qsTr(modelData.tip)
                    onClicked: { page.step(modelData.frames, modelData.seconds); pos.slider.forceActiveFocus() }
                }
            }
            Button {
                text: qsTr("snapshot.sharpest_nearby")
                iconName: "focus"
                enabled: !page.busy.sharp
                B.ToolTip.text: qsTr("snapshot.sharpest_nearby_tip")
                onClicked: page.findSharpest()
            }
            Text {
                height: Ui.control
                verticalAlignment: Text.AlignVCenter
                text: page.texts.pos
                color: Skin.c.accent
                font.family: Ui.mono
                font.pixelSize: Ui.text
                font.weight: Font.DemiBold
            }
            Row {
                spacing: Ui.s2
                Label { height: Ui.control; text: qsTr("snapshot.go_to") }
                Field {
                    variable: page.vars.goto_var
                    implicitWidth: 130
                    mono: true
                    onAccepted: page.goto()
                    B.ToolTip.text: qsTr("snapshot.a_time_1_02_5_or_a")
                    B.ToolTip.visible: hovered
                    B.ToolTip.delay: 600
                }
            }
        }
        Hint { Layout.fillWidth: true; text: qsTr("snapshot.keys_and_one_frame_with_shift_one") }
    }

    Section {
        iconName: "image"
        title: qsTr("snapshot.picture")
        GridLayout {
            Layout.fillWidth: true
            columns: root.wide ? 3 : 2
            columnSpacing: Ui.s4
            Repeater {
                model: root.pic.checks
                delegate: Check {
                    required property var modelData
                    Layout.fillWidth: true
                    text: modelData.text
                    variable: modelData.var
                    enabled: root.pic.canUse[modelData.key] !== false
                    B.ToolTip.text: modelData.tip
                    B.ToolTip.visible: hovered && modelData.tip !== ""
                    B.ToolTip.delay: 600
                }
            }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s4
            Repeater {
                model: [
                    { label: "snapshot.size", v: "size_var", choices: root.pic.sizeChoices },
                    { label: "snapshot.sharpen", v: "sharpen_var", choices: root.pic.sharpenChoices },
                    { label: "snapshot.noise_reduction", v: "denoise_var", choices: root.pic.denoiseChoices }
                ]
                delegate: Row {
                    required property var modelData
                    spacing: Ui.s2
                    Label { height: Ui.control; text: qsTr(parent.modelData.label) }
                    Choice { variable: root.pic.vars[parent.modelData.v]; model: parent.modelData.choices }
                }
            }
        }
        GridLayout {
            Layout.fillWidth: true
            columns: root.wide ? 4 : 2
            columnSpacing: Ui.s4
            Slider { Layout.fillWidth: true; label: qsTr("snapshot.brightness"); variable: root.pic.vars.brightness_var; from: -0.3; to: 0.3; step: 0.01 }
            Slider { Layout.fillWidth: true; label: qsTr("snapshot.contrast"); variable: root.pic.vars.contrast_var; from: 0.5; to: 1.5; step: 0.01 }
            Slider { Layout.fillWidth: true; label: qsTr("snapshot.saturation"); variable: root.pic.vars.saturation_var; from: 0; to: 2; step: 0.01 }
            Button { text: qsTr("snapshot.reset"); iconName: "rotate-ccw"; Layout.alignment: Qt.AlignBottom; onClicked: page.resetPicture() }
        }
    }

    // saving
    Flow {
        Layout.fillWidth: true
        spacing: Ui.s3
        Button {
            kind: "primary"
            iconName: "camera"
            text: qsTr("snapshot.save_screenshot_2")
            implicitHeight: 44
            enabled: !page.busy.save
            B.ToolTip.text: qsTr("snapshot.save_this_frame_as_a_png_ctrl")
            onClicked: page.render()
        }
        Button {
            implicitHeight: 44
            iconName: "zap"
            text: qsTr("snapshot.quick_save")
            enabled: !page.busy.save
            B.ToolTip.text: qsTr("snapshot.save_straight_into_the_last_folder_you")
            onClicked: page.quickSave()
        }
        Button {
            implicitHeight: 44
            kind: "ghost"
            iconName: "folder-open"
            text: qsTr("common.open_folder")
            onClicked: page.openFolder("")
        }
        Text {
            height: 44
            verticalAlignment: Text.AlignVCenter
            text: page.texts.size
            color: Skin.c.textDim
            font.pixelSize: Ui.text
        }
    }
    Label {
        Layout.fillWidth: true
        visible: text !== ""
        text: page.texts.result
        color: root.toneColour(page.tones.result)
        HoverHandler { cursorShape: page.tones.result === "ok" ? Qt.PointingHandCursor : Qt.ArrowCursor }
        TapHandler { onTapped: page.reveal_saved() }
    }
}
