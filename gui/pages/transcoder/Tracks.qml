import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Tracks & Remux: a file's tracks kept, dropped, ordered and labelled - no re-encoding.
PageView {
    id: root
    subtitle: qsTr("tracks.keep_drop_reorder_and_label_tracks_add")
    readonly property bool chosen: page.selected >= 0

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_file") }
    }

    Section {
        iconName: "list-ordered"
        title: qsTr("tracks.tracks_in_output_order")

        Rectangle {
            Layout.fillWidth: true
            implicitHeight: Math.max(1, Math.min(view.count, 7)) * 52 + 8
            radius: Ui.radiusSmall
            color: Skin.c.field
            border.color: Skin.c.line
            ListView {
                id: view
                anchors.fill: parent
                anchors.margins: 4
                clip: true
                model: page.rows
                boundsBehavior: Flickable.StopAtBounds
                B.ScrollBar.vertical: B.ScrollBar {}
                delegate: Rectangle {
                    id: row
                    required property var modelData
                    required property int index
                    width: ListView.view.width
                    height: 52
                    radius: Ui.radiusSmall - 2
                    color: modelData.selected ? Skin.c.accentSoft : (hover.hovered ? Skin.c.cardHover : "transparent")
                    opacity: modelData.keep ? 1 : 0.55
                    HoverHandler { id: hover }
                    TapHandler {
                        onTapped: page.select(row.index)
                        onDoubleTapped: page.keepRow(row.index)
                    }
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: Ui.s2
                        anchors.rightMargin: Ui.s2
                        spacing: Ui.s3
                        B.CheckBox {
                            id: keepBox
                            checked: row.modelData.keep
                            onToggled: page.keepRow(row.index)
                            indicator: Rectangle {
                                implicitWidth: 18; implicitHeight: 18; radius: 5
                                y: (keepBox.height - height) / 2
                                color: keepBox.checked ? Skin.c.accent : Skin.c.field
                                border.color: keepBox.checked ? Skin.c.accent : Skin.c.lineStrong
                                Icon { anchors.centerIn: parent; name: keepBox.checked ? "check" : ""; size: 13; color: Skin.c.textOnAccent }
                            }
                            B.ToolTip.visible: hovered
                            B.ToolTip.delay: 600
                            B.ToolTip.text: qsTr("tracks.col_keep")
                        }
                        Rectangle {
                            implicitWidth: kindText.implicitWidth + 14
                            implicitHeight: 22
                            radius: 11
                            color: Skin.c.raised
                            border.color: Skin.c.line
                            Text { id: kindText; anchors.centerIn: parent; text: row.modelData.kind; color: Skin.c.text; font.pixelSize: Ui.textSmall }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Text {
                                Layout.fillWidth: true
                                text: row.modelData.what
                                color: Skin.c.fieldText
                                font.pixelSize: Ui.text
                                elide: Text.ElideRight
                            }
                            Text {
                                Layout.fillWidth: true
                                text: [row.modelData.lang, row.modelData.title, row.modelData.flags, row.modelData.from]
                                      .filter(function(s) { return s !== "" }).join("  ·  ")
                                color: Skin.c.textDim
                                font.pixelSize: Ui.textSmall
                                elide: Text.ElideRight
                            }
                        }
                    }
                }
            }
            Hint {
                anchors.centerIn: parent
                visible: view.count === 0
                text: qsTr("files.drop_or_browse")
            }
        }

        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { text: qsTr("tracks.col_keep"); iconName: "check-check"; enabled: root.chosen; onClicked: page.toggle_keep() }
            Button { iconName: "arrow-up"; enabled: root.chosen; onClicked: page.move(-1); B.ToolTip.text: qsTr("tracks.move_up") }
            Button { iconName: "arrow-down"; enabled: root.chosen; onClicked: page.move(1); B.ToolTip.text: qsTr("tracks.move_down") }
            Button { text: qsTr("tracks.add_audio_or_subtitles"); iconName: "plus"; onClicked: page.add_track_file() }
            Button { text: qsTr("tracks.save_track_as_a_file"); iconName: "save"; enabled: root.chosen; onClicked: page.save_track() }
        }

        GridLayout {
            Layout.fillWidth: true
            enabled: root.chosen
            opacity: enabled ? 1 : 0.5
            columns: width > 640 ? 4 : 2
            columnSpacing: Ui.s3
            rowSpacing: Ui.s2
            Label { text: qsTr("common.language") }
            PickField {
                Layout.fillWidth: true
                variable: page.vars.lang_var
                model: page.languageChoices
                onChosen: page.apply_edit()
                onFinished: page.apply_edit()
            }
            Label { text: qsTr("chapter_markers.title") }
            Field { Layout.fillWidth: true; variable: page.vars.title_var; onEditingFinished: page.apply_edit() }
        }
        RowLayout {
            enabled: root.chosen
            opacity: enabled ? 1 : 0.5
            spacing: Ui.s4
            Check { text: qsTr("adv.star_default"); variable: page.vars.default_var }
            Check { text: qsTr("tracks.forced"); variable: page.vars.forced_var }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s3
            visible: page.parts.languages.ticks.length > 0 || page.parts.languages.hint !== ""
            Label { text: qsTr("tracks.languages"); Layout.alignment: Qt.AlignTop }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                Flow {
                    Layout.fillWidth: true
                    spacing: Ui.s3
                    Repeater {
                        model: page.parts.languages.ticks
                        delegate: Check {
                            required property var modelData
                            text: modelData.label
                            checked: modelData.kept
                            onToggled: page.parts.languages.toggle(modelData.code, checked)
                        }
                    }
                }
                Hint { text: page.parts.languages.hint; Layout.fillWidth: true }
            }
        }
    }

    Section {
        iconName: "file-output"
        title: qsTr("section.output")
        FormRow {
            label: qsTr("screen_recorder.container")
            labelWidth: 150
            Choice { variable: page.vars.container_var; model: page.containerChoices; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("tracks.file_title")
            labelWidth: 150
            Field { variable: page.vars.file_title; Layout.fillWidth: true }
        }
        Check { text: qsTr("tracks.keep_chapters"); variable: page.vars.chapters_var; Layout.fillWidth: true }
        Notice { text: page.notes; tone: "warn" }
        OutputRow { box: page.parts.out_row }
    }

    RenderButton { page: root.page; text: qsTr("tracks.remux_no_re_encoding"); iconName: "list-ordered" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
