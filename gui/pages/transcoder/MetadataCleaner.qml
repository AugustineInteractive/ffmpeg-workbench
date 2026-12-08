import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Metadata Cleaner: location, device, dates and names taken out - nothing re-encoded.
PageView {
    id: root
    subtitle: qsTr("metadata_cleaner.remove_location_device_dates_and_names_from")

    Section {
        iconName: "files"
        title: qsTr("metadata_cleaner.file_what_it_contains")
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 300
            radius: Ui.radiusSmall
            color: drop.containsDrag ? Skin.c.accentSoft : Skin.c.field
            border.width: drop.containsDrag ? 2 : 1
            border.color: drop.containsDrag ? Skin.c.focus : Skin.c.line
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
                    width: ListView.view.width
                    height: modelData.file ? 36 : 28
                    radius: Ui.radiusSmall - 2
                    color: modelData.selected ? Skin.c.accentSoft : (hover.hovered ? Skin.c.cardHover : "transparent")
                    HoverHandler { id: hover }
                    TapHandler {
                        onTapped: row.modelData.file ? page.choose(row.modelData.path)
                                                     : page.toggle(row.modelData.path, row.modelData.index)
                    }
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: row.modelData.file ? Ui.s2 : Ui.s6
                        anchors.rightMargin: Ui.s2
                        spacing: Ui.s2
                        Icon {
                            name: row.modelData.file ? "file" : (!row.modelData.tag ? "dot" : row.modelData.kept ? "square" : "square-check")
                            size: 15
                            color: row.modelData.file ? Skin.c.textDim : row.modelData.kept ? Skin.c.textDim : Skin.c.accent
                        }
                        Text {
                            Layout.preferredWidth: parent.width * 0.45
                            text: row.modelData.text
                            color: row.modelData.kept ? Skin.c.textDim : Skin.c.fieldText
                            font.pixelSize: Ui.text
                            font.weight: row.modelData.file ? Font.DemiBold : Font.Normal
                            elide: Text.ElideMiddle
                        }
                        Text {
                            Layout.fillWidth: true
                            text: row.modelData.value
                            color: Skin.c.textDim
                            font.pixelSize: Ui.textSmall
                            elide: Text.ElideRight
                        }
                    }
                }
            }
            Column {
                anchors.centerIn: parent
                spacing: Ui.s2
                visible: view.count === 0
                Icon { anchors.horizontalCenter: parent.horizontalCenter; name: "shield-check"; size: 28; color: Skin.c.textDim }
                Hint { anchors.horizontalCenter: parent.horizontalCenter; text: qsTr("files.drop_or_browse") }
            }
            DropArea {
                id: drop
                anchors.fill: parent
                onDropped: function(e) { if (e.hasUrls && page.drop(e.urls)) e.acceptProposedAction() }
            }
        }
        Hint { text: qsTr("metadata_cleaner.everything_ticked_is_removed_click_a_line"); Layout.fillWidth: true }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { text: qsTr("metadata_cleaner.add_files"); iconName: "file-plus"; onClicked: page.add() }
            Button { text: qsTr("metadata_cleaner.remove"); iconName: "trash-2"; onClicked: page.remove() }
            Button { text: qsTr("metadata_cleaner.clear"); iconName: "eraser"; enabled: page.count > 0; onClicked: page.clear() }
            Hint { text: qsTr("metadata_cleaner.photos_too"); height: Ui.control; verticalAlignment: Text.AlignVCenter }
        }
    }

    Section {
        iconName: "lock"
        title: qsTr("metadata_cleaner.keep")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s4
            Check { text: qsTr("metadata_cleaner.track_languages_which_audio_is_english"); variable: page.vars.keep_lang }
            Check { text: qsTr("metadata_cleaner.subtitles"); variable: page.vars.keep_subs }
            Check { text: qsTr("metadata_cleaner.chapters_and_their_titles"); variable: page.vars.keep_chapters }
            Check { text: qsTr("metadata_cleaner.cover_picture"); variable: page.vars.keep_cover }
        }
        Check { text: qsTr("metadata_cleaner.deep_clean_also_remove_encoder_notes_inside"); variable: page.vars.deep; Layout.fillWidth: true }
    }

    Section {
        iconName: "tag"
        Check { text: qsTr("metadata_cleaner.also_add_or_change_tags_optional"); variable: page.vars.tags_on; Layout.fillWidth: true }
        GridLayout {
            Layout.fillWidth: true
            visible: !!page.vars.tags_on.value
            columns: width > 640 ? 4 : 2
            columnSpacing: Ui.s3
            rowSpacing: Ui.s2
            Repeater {
                model: page.tagFields
                delegate: RowLayout {
                    required property var modelData
                    Layout.fillWidth: true
                    Layout.columnSpan: 2
                    spacing: Ui.s2
                    Label { text: modelData.label; Layout.preferredWidth: 110 }
                    Field { variable: modelData.var; Layout.fillWidth: true }
                }
            }
        }
        Hint {
            visible: !!page.vars.tags_on.value
            text: qsTr("metadata_cleaner.empty_boxes_add_nothing_the_tags_go")
            Layout.fillWidth: true
        }
    }

    Section {
        iconName: "folder-output"
        title: qsTr("common.output")
        Radio { text: qsTr("metadata_cleaner.save_next_to_each_original_as_name"); variable: page.vars.where_var; value: "next"; Layout.fillWidth: true }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Radio { text: qsTr("metadata_cleaner.into_folder"); variable: page.vars.where_var; value: "folder" }
            FileRow {
                box: page.parts._folder_row
                enabled: page.vars.where_var.value === "folder"
                opacity: enabled ? 1 : 0.5
            }
        }
    }

    RenderButton { page: root.page; text: qsTr("metadata_cleaner.clean_files"); iconName: "shield-check" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
