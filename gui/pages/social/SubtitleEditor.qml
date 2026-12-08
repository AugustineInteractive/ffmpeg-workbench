import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Subtitle Editor: the lines beside the video they're drawn on; edit, move, save.
PageView {
    id: root
    subtitle: qsTr("subtitle_editor.subtitle")
    maxWidth: 1180
    readonly property bool wide: width >= 1000

    Section {
        iconName: "files"
        title: qsTr("common.files")
        FileRow { box: page.parts.sub_row; label: qsTr("subtitle_editor.subtitles") }
        FileRow { box: page.parts.video_row; label: qsTr("subtitle_editor.video") }
    }

    Section {
        GridLayout {
            Layout.fillWidth: true
            columns: root.wide ? 2 : 1
            columnSpacing: Ui.s4
            rowSpacing: Ui.s3

            // the lines, and what can be done to them
            ColumnLayout {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignTop
                spacing: Ui.s2
                CueTable {
                    id: table
                    Layout.fillWidth: true
                    Layout.preferredHeight: root.wide ? 380 : 300
                    lines: page.parts.lines
                    onEditWords: words.forceActiveFocus()
                    onDeleteChosen: page.delete_lines()
                }
                Flow {
                    Layout.fillWidth: true
                    spacing: Ui.s1
                    Button { iconName: "plus"; text: qsTr("subtitle_editor.actions.add_line"); enabled: page.usable.add_line; onClicked: page.add_line() }
                    Button { iconName: "scissors"; text: qsTr("subtitle_editor.actions.split"); enabled: page.usable.split; onClicked: page.split_line() }
                    Button { iconName: "link"; text: qsTr("subtitle_editor.actions.join"); enabled: page.usable.join; onClicked: page.join_lines() }
                    Button { iconName: "trash-2"; text: qsTr("subtitle_editor.actions.delete"); enabled: page.usable.delete; onClicked: page.delete_lines() }
                    Button { iconName: "undo-2"; text: qsTr("subtitle_editor.actions.undo"); enabled: page.usable.undo; onClicked: page.undo() }
                    Button { iconName: "redo-2"; text: qsTr("subtitle_editor.actions.redo"); enabled: page.usable.redo; onClicked: page.redo() }
                }
            }

            // the video, with the subtitles drawn on it
            ColumnLayout {
                Layout.fillWidth: true
                Layout.preferredWidth: root.wide ? 440 : -1
                Layout.maximumWidth: root.wide ? 480 : 100000
                Layout.alignment: Qt.AlignTop
                spacing: Ui.s2
                Preview {
                    preview: page.parts.preview.frames
                    controls: false
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.round(width * 9 / 16)
                    Hint {
                        anchors.centerIn: parent
                        width: parent.width - Ui.s6
                        horizontalAlignment: Text.AlignHCenter
                        visible: page.parts.preview.note !== ""
                        text: page.parts.preview.note
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    Keys.onPressed: function(e) {
                        var big = (e.modifiers & Qt.ShiftModifier) !== 0
                        if (e.key === Qt.Key_Comma || e.key === Qt.Key_Less) { page.parts.preview.stepBy(big ? 0 : -1, big ? -1 : 0); e.accepted = true }
                        else if (e.key === Qt.Key_Period || e.key === Qt.Key_Greater) { page.parts.preview.stepBy(big ? 0 : 1, big ? 1 : 0); e.accepted = true }
                    }
                    Slider {
                        Layout.fillWidth: true
                        variable: page.parts.preview.posVar
                        from: 0
                        to: Math.max(0.01, page.parts.preview.length)
                        step: 0.01
                        enabled: page.parts.preview.length > 0
                    }
                    Button { kind: "ghost"; small: true; iconName: "chevron-left"; B.ToolTip.text: qsTr("hotkeys.action.tools.frame_back"); onClicked: page.parts.preview.stepBy(-1, 0) }
                    Button { kind: "ghost"; small: true; iconName: "chevron-right"; B.ToolTip.text: qsTr("hotkeys.action.tools.frame_forward"); onClicked: page.parts.preview.stepBy(1, 0) }
                }
                Button {
                    iconName: page.parts.preview.playing ? "square" : "play"
                    text: page.parts.preview.playing ? qsTr("subtitle_editor.stop_playing") : qsTr("subtitle_editor.play_line")
                    enabled: page.usable.play || page.parts.preview.playing
                    onClicked: page.play_line()
                }
            }
        }
    }

    GridLayout {
        Layout.fillWidth: true
        columns: root.wide ? 2 : 1
        columnSpacing: Ui.s4
        rowSpacing: Ui.s4

        Section {
            Layout.alignment: Qt.AlignTop
            iconName: "pencil"
            title: qsTr("subtitle_editor.this_line")
            enabled: page.parts.line.enabled
            Flow {
                Layout.fillWidth: true
                spacing: Ui.s2
                Label { text: qsTr("subtitle_editor.shown_from"); height: Ui.control }
                MomentField { moment: page.parts.line.startMoment; fieldWidth: 120 }
                Label { text: qsTr("subtitle_editor.to"); height: Ui.control; dim: true }
                MomentField { moment: page.parts.line.endMoment; fieldWidth: 120 }
                Label { text: page.parts.line.length; height: Ui.control; dim: true }
            }
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 96
                radius: Ui.radiusSmall
                color: Skin.c.field
                border.width: words.activeFocus ? 2 : 1
                border.color: words.activeFocus ? Skin.c.focus : Skin.c.line
                opacity: enabled ? 1 : 0.5
                B.ScrollView {
                    anchors.fill: parent
                    anchors.margins: 1
                    B.TextArea {
                        id: words
                        text: page.parts.line.words
                        onTextChanged: page.parts.line.type_words(text)
                        onActiveFocusChanged: if (!activeFocus) page.parts.line.flush()
                        wrapMode: TextEdit.Wrap
                        color: Skin.c.fieldText
                        selectionColor: Skin.c.accent
                        selectedTextColor: Skin.c.textOnAccent
                        font.pixelSize: Ui.textLarge
                        selectByMouse: true
                        background: null
                        Keys.onPressed: function(e) {
                            if (!(e.modifiers & Qt.ControlModifier)) return
                            if (e.key === Qt.Key_Z && (e.modifiers & Qt.ShiftModifier)) { page.redo(); e.accepted = true }
                            else if (e.key === Qt.Key_Z) { page.undo(); e.accepted = true }
                            else if (e.key === Qt.Key_Y) { page.redo(); e.accepted = true }
                        }
                    }
                }
            }
            Label {
                visible: text !== ""
                text: page.parts.line.problem
                color: Skin.c.bad
                Layout.fillWidth: true
            }
            Hint { text: qsTr("subtitle_editor.line_hint"); Layout.fillWidth: true }
        }

        Section {
            Layout.alignment: Qt.AlignTop
            iconName: "move-horizontal"
            title: qsTr("subtitle_editor.move_lines")
            Flow {
                Layout.fillWidth: true
                spacing: Ui.s2
                Label { text: qsTr("subtitle_editor.move_by"); height: Ui.control }
                Field { variable: page.parts.shift.amountVar; implicitWidth: 80; mono: true }
                Label { text: qsTr("subtitle_editor.seconds"); height: Ui.control; dim: true }
                Button { text: qsTr("subtitle_editor.earlier"); onClicked: page.parts.shift.go(-1) }
                Button { text: qsTr("subtitle_editor.later"); onClicked: page.parts.shift.go(1) }
            }
            Label { text: qsTr("subtitle_editor.which_lines") }
            Repeater {
                model: page.parts.shift.scopes
                delegate: Radio {
                    required property var modelData
                    text: modelData.text
                    value: modelData.value
                    variable: page.parts.shift.scopeVar
                }
            }
            Hint { text: qsTr("subtitle_editor.move_hint"); Layout.fillWidth: true }
        }
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: Ui.s2
        Button {
            kind: "primary"
            iconName: "save"
            text: qsTr("subtitle_editor.save")
            enabled: page.usable.save
            implicitHeight: 44
            onClicked: page.save()
        }
        Button { iconName: "save-all"; text: qsTr("subtitle_editor.save_as"); enabled: page.usable.save; onClicked: page.save_as() }
        Button { kind: "ghost"; iconName: "folder-open"; text: qsTr("common.open_folder"); onClicked: page.showFolder() }
        Label {
            text: page.status
            dim: true
            Layout.fillWidth: true
            wrapMode: Text.Wrap
        }
    }
}
