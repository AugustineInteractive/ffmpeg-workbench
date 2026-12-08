import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// Thumbnail Maker: a frame as a picture - sized, adjusted, captioned - or a
// frame every few seconds into a folder.
PageView {
    id: root
    subtitle: qsTr("thumbnail.subtitle")
    readonly property var frame: page.parts._frame
    readonly property var caption: page.parts._caption
    readonly property var batch: page.parts._batch

    Section {
        FileRow { box: page.parts.src_box; label: qsTr("common.source_video") }
    }

    Section {
        iconName: "image"
        title: qsTr("thumbnail.frame_section")
        Preview {
            Layout.fillWidth: true
            Layout.preferredHeight: 320
            preview: root.frame.view
            controls: false
            color: Skin.c.window
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Label { text: qsTr("thumbnail.scrub_label") }
            B.Slider {
                id: pos
                Layout.fillWidth: true
                from: 0
                to: Math.max(0.1, root.frame.length)
                value: Number(root.frame.at.value)
                enabled: root.frame.length > 0
                onMoved: root.frame.at.value = value
                Keys.onPressed: function(e) {
                    if (e.text === ",") { root.frame.nudge(-1 / 30); e.accepted = true }
                    else if (e.text === ".") { root.frame.nudge(1 / 30); e.accepted = true }
                }
                background: Rectangle {
                    x: pos.leftPadding; y: pos.topPadding + pos.availableHeight / 2 - 2
                    width: pos.availableWidth; height: 4; radius: 2; color: Skin.c.line
                    Rectangle { width: pos.visualPosition * parent.width; height: 4; radius: 2; color: Skin.c.accent }
                }
                handle: Rectangle {
                    x: pos.leftPadding + pos.visualPosition * (pos.availableWidth - width)
                    y: pos.topPadding + pos.availableHeight / 2 - 7
                    width: 14; height: 14; radius: 7; color: Skin.c.text
                }
            }
            Text { text: root.frame.timeText; color: Skin.c.accent; font.family: Ui.mono; font.pixelSize: Ui.text; font.weight: Font.Bold }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { kind: "primary"; small: true; iconName: "eye"; text: qsTr("thumbnail.preview_button"); onClicked: page.play_from_here() }
            Button { small: true; iconName: "chevrons-left"; text: "-1s"; onClicked: root.frame.nudge(-1) }
            Button { small: true; iconName: "chevron-left"; text: "-0.1s"; onClicked: root.frame.nudge(-0.1) }
            Button { small: true; iconName: "chevron-right"; text: "+0.1s"; onClicked: root.frame.nudge(0.1) }
            Button { small: true; iconName: "chevrons-right"; text: "+1s"; onClicked: root.frame.nudge(1) }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s1
            Button {
                small: true
                iconName: root.frame.looking ? "loader" : "sparkles"
                text: root.frame.looking ? qsTr("thumbnail.looking") : qsTr("thumbnail.suggest_frames")
                enabled: !root.frame.looking
                onClicked: root.frame.suggest()
            }
            Repeater {
                model: root.frame.found
                delegate: Button {
                    required property var modelData
                    small: true
                    kind: "ghost"
                    text: modelData.text
                    onClicked: root.frame.go_to(modelData.at)
                }
            }
        }
    }

    Section {
        iconName: "ratio"
        title: qsTr("thumbnail.output_size_section")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s3
            Repeater {
                model: page.parts._size.sizes
                delegate: Radio {
                    required property var modelData
                    text: modelData.text
                    value: modelData.value
                    variable: page.parts._size.choice
                }
            }
        }
        FormRow {
            label: qsTr("thumbnail.fit_label")
            Choice {
                variable: page.parts._size.fitBox.text; model: page.parts._size.fitBox.labels
                Layout.fillWidth: true
                B.ToolTip.text: qsTr("thumbnail.fit_tip")
                B.ToolTip.visible: hovered
                B.ToolTip.delay: 600
            }
        }
    }

    Section {
        iconName: "sun"
        title: qsTr("thumbnail.adjustments_section")
        GridLayout {
            Layout.fillWidth: true
            columns: 3
            columnSpacing: Ui.s5
            Slider { Layout.fillWidth: true; label: qsTr("thumbnail.brightness_label"); variable: page.parts._adjust.vars.brightness; from: -0.5; to: 0.5; step: 0.02 }
            Slider { Layout.fillWidth: true; label: qsTr("thumbnail.contrast_label"); variable: page.parts._adjust.vars.contrast; from: 0.5; to: 2.0; step: 0.05 }
            Slider { Layout.fillWidth: true; label: qsTr("thumbnail.saturation_label"); variable: page.parts._adjust.vars.saturation; from: 0; to: 3; step: 0.05 }
        }
    }

    Section {
        iconName: "type"
        title: qsTr("thumbnail.text_overlay_section")
        Check { text: qsTr("thumbnail.add_text_checkbox"); variable: root.caption.vars.use }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: Ui.s3
            enabled: root.caption.vars.use.value
            opacity: enabled ? 1 : 0.5
            FormRow {
                label: qsTr("thumbnail.text_label")
                labelWidth: 110
                Field { variable: root.caption.vars.text; Layout.fillWidth: true }
            }
            Flow {
                Layout.fillWidth: true
                spacing: Ui.s3
                Row { spacing: Ui.s2; Label { text: qsTr("thumbnail.text_size_label"); anchors.verticalCenter: parent.verticalCenter } Field { variable: root.caption.vars.size; implicitWidth: 70; mono: true } }
                Row { spacing: Ui.s2; Label { text: qsTr("thumbnail.text_color_label"); anchors.verticalCenter: parent.verticalCenter } Choice { variable: root.caption.vars.colour; model: root.caption.lists.colours; implicitWidth: 130 } }
                Row { spacing: Ui.s2; Label { text: qsTr("thumbnail.text_position_label"); anchors.verticalCenter: parent.verticalCenter } Choice { variable: root.caption.vars.place; model: root.caption.lists.places; implicitWidth: 150 } }
                Check { text: qsTr("thumbnail.stroke_checkbox"); variable: root.caption.vars.outline }
            }
        }
    }

    Section {
        iconName: "folder-output"
        title: qsTr("thumbnail.batch_section")
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Check { text: qsTr("thumbnail.extract_every_label"); variable: root.batch.vars.on }
            Field { variable: root.batch.vars.interval; implicitWidth: 70; mono: true; enabled: root.batch.vars.on.value }
            Hint { text: qsTr("thumbnail.seconds_to_folder_hint"); Layout.fillWidth: true; enabled: root.batch.vars.on.value }
        }
    }

    Section {
        iconName: "file-output"
        title: qsTr("section.output")
        OutputRow {
            box: page.parts._out_row
            label: qsTr("encode_queue.output_label")
            enabled: !root.batch.vars.on.value
            opacity: enabled ? 1 : 0.5
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s3
            Label { text: qsTr("common.format") }
            Repeater {
                model: page.formats
                delegate: Radio {
                    required property var modelData
                    text: modelData.text
                    value: modelData.value
                    variable: page.vars._fmt_var
                }
            }
            Item { Layout.fillWidth: true }
        }
    }
    RenderButton { page: root.page; text: qsTr("tab.thumbnail_maker"); iconName: "image" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 4 }
}
