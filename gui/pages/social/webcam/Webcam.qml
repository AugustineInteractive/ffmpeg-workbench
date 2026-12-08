import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Webcam Studio: the live picture with the layer stack beside it, Record /
// Photo / React, then the chosen layer's settings (and the whole video's) in
// tabs, and where the recording goes.
PageView {
    id: root
    subtitle: qsTr("toolinfo.webcam_studio")
    maxWidth: 1180
    readonly property var takes: page.parts.takes
    readonly property bool wide: width > 980

    ReactionWindow { feeds: root.takes.reactionFeeds }

    GridLayout {
        Layout.fillWidth: true
        columns: root.wide ? 2 : 1
        columnSpacing: Ui.s4
        rowSpacing: Ui.s3

        ColumnLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 620
            Layout.alignment: Qt.AlignTop
            spacing: Ui.s1
            LiveView {
                page: root.page
                Layout.fillWidth: true
                Layout.preferredHeight: width * 9 / 16
            }
            Label {
                Layout.fillWidth: true
                text: page.parts.live.status
                dim: true
                font.pixelSize: Ui.textSmall
                font.family: Ui.mono
                elide: Text.ElideRight
                wrapMode: Text.NoWrap
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 420
            Layout.alignment: Qt.AlignTop
            spacing: Ui.s3
            LayerStack { page: root.page }

            // Record, a photo, reacting full screen
            Flow {
                Layout.fillWidth: true
                spacing: Ui.s2
                Button {
                    kind: root.takes.isRecording ? "normal" : "danger"
                    iconName: root.takes.isRecording ? "square" : "circle-dot"
                    implicitHeight: 40
                    text: root.takes.recordText
                    onClicked: root.takes.toggle_record()
                }
                Button { text: qsTr("webcam.photo"); iconName: "camera"; implicitHeight: 40; onClicked: page.photo() }
                Button { text: qsTr("webcam.react"); iconName: "clapperboard"; implicitHeight: 40; onClicked: root.takes.react() }
            }
            Flow {
                Layout.fillWidth: true
                spacing: Ui.s3
                Row {
                    spacing: Ui.s2
                    Label { height: Ui.control; text: qsTr("webcam.count_down") }
                    Choice { implicitWidth: 80; variable: page.parts.record_timer.vars.countdown_var; model: page.parts.record_timer.countdownChoices }
                    Label { height: Ui.control; text: "s"; dim: true }
                }
                Row {
                    spacing: Ui.s2
                    Label { height: Ui.control; text: qsTr("webcam.stop_after") }
                    Field {
                        implicitWidth: 80
                        mono: true
                        variable: page.parts.record_timer.vars.limit_var
                        B.ToolTip.text: qsTr("webcam.stop_after_tip")
                        B.ToolTip.visible: hovered
                        B.ToolTip.delay: 600
                    }
                }
            }
            Repeater {
                model: page.choices.modes
                delegate: Radio {
                    required property string modelData
                    Layout.fillWidth: true
                    text: modelData
                    variable: page.vars.mode_var
                }
            }
        }
    }

    // a take waiting: change the look, then save it (or throw it away)
    Section {
        visible: root.takes.hasTake
        iconName: "film"
        title: qsTr("webcam.take")
        Label { Layout.fillWidth: true; text: root.takes.takeText }
        RowLayout {
            Layout.fillWidth: true
            RenderButton { page: root.page; text: qsTr("webcam.save_take"); iconName: "save"; Layout.fillWidth: false }
            Button { text: qsTr("webcam.discard_take"); iconName: "trash-2"; onClicked: root.takes.discard() }
            Item { Layout.fillWidth: true }
        }
    }

    // the settings: the chosen layer's, then the whole video's
    Section {
        Label {
            Layout.fillWidth: true
            text: page.editingLabel
            font.weight: Font.DemiBold
            color: page.tab >= 6 ? Skin.c.textDim : Skin.c.text
        }
        Flow {
            Layout.fillWidth: true
            spacing: 4
            Repeater {
                model: page.tabNames
                delegate: Button {
                    required property string modelData
                    required property int index
                    small: true
                    text: modelData
                    kind: page.tab === index ? "primary" : (index >= 6 ? "ghost" : "normal")
                    onClicked: page.tab = index
                }
            }
        }
        Rectangle { Layout.fillWidth: true; height: 1; color: Skin.c.line }
        // the tab shown (the others are left out of the layout)
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 0
            Item {
                visible: page.tab === 0
                Layout.fillWidth: true
                implicitHeight: sourceTab.implicitHeight
                SourceTab { id: sourceTab; page: root.page; anchors.left: parent.left; anchors.right: parent.right }
                DropArea {
                    anchors.fill: parent
                    onDropped: function(d) { if (d.hasUrls && root.page.dropOnLayer(-1, d.urls)) d.acceptProposedAction() }
                }
            }
            LookTab { page: root.page; wide: root.wide; visible: page.tab === 1; Layout.fillWidth: true }
            EffectsTab { page: root.page; wide: root.wide; visible: page.tab === 2; Layout.fillWidth: true }
            FaceTab { page: root.page; wide: root.wide; visible: page.tab === 3; Layout.fillWidth: true }
            BackgroundTab { page: root.page; wide: root.wide; visible: page.tab === 4; Layout.fillWidth: true }
            PositionTab { page: root.page; wide: root.wide; visible: page.tab === 5; Layout.fillWidth: true }
            CanvasTab { page: root.page; visible: page.tab === 6; Layout.fillWidth: true }
            OverlaysTab { page: root.page; wide: root.wide; visible: page.tab === 7; Layout.fillWidth: true }
            SoundTab { page: root.page; visible: page.tab === 8; Layout.fillWidth: true }
            PhotoTab { page: root.page; visible: page.tab === 9; Layout.fillWidth: true }
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    LogView { Layout.fillWidth: true; log: page.log; lines: 3 }
}
