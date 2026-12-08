import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// Batch Joiner: a queue of clips joined in order into one file.
PageView {
    id: root
    subtitle: qsTr("batch_joiner.desc")

    Section {
        iconName: "list-video"
        title: qsTr("batch_joiner.sect_video_queue")
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 280
            radius: Ui.radiusSmall
            color: drop.containsDrag ? Skin.c.accentSoft : Skin.c.field
            border.width: drop.containsDrag ? 2 : 1
            border.color: drop.containsDrag ? Skin.c.focus : Skin.c.line
            ListView {
                id: list
                anchors.fill: parent
                anchors.margins: 1
                clip: true
                model: page.files
                currentIndex: page.chosen
                B.ScrollBar.vertical: B.ScrollBar {}
                delegate: Rectangle {
                    id: item
                    required property var modelData
                    required property int index
                    width: ListView.view.width
                    height: 40
                    color: index === page.chosen ? Skin.c.accentSoft : (hov.hovered ? Skin.c.cardHover : "transparent")
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: Ui.s3
                        anchors.rightMargin: Ui.s3
                        spacing: Ui.s3
                        Text { text: (item.index + 1) + "."; color: Skin.c.textDim; font.family: Ui.mono; font.pixelSize: Ui.textSmall }
                        Icon { name: "film"; size: 16; color: Skin.c.textDim }
                        Label { text: item.modelData.name; elide: Text.ElideMiddle; wrapMode: Text.NoWrap; Layout.fillWidth: true }
                        Hint { text: item.modelData.folder; elide: Text.ElideLeft; wrapMode: Text.NoWrap; Layout.maximumWidth: 320 }
                    }
                    HoverHandler { id: hov }
                    TapHandler { onTapped: page.choose(item.index) }
                }
            }
            Column {
                anchors.centerIn: parent
                spacing: Ui.s2
                visible: list.count === 0
                Icon { anchors.horizontalCenter: parent.horizontalCenter; name: "file-video"; size: 32; color: Skin.c.textDim }
                Hint { text: qsTr("files.drop_or_browse") }
            }
            DropArea {
                id: drop
                anchors.fill: parent
                onDropped: function(e) { if (e.hasUrls && page.dropFiles(e.urls)) e.acceptProposedAction() }
            }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { iconName: "plus"; text: qsTr("batch_joiner.btn_add_files"); onClicked: page.act("add") }
            Button { iconName: "folder-plus"; text: qsTr("batch_joiner.btn_add_folder"); onClicked: page.act("folder") }
            Button { iconName: "arrow-up"; text: qsTr("batch_joiner.btn_move_up"); enabled: page.chosen > 0; onClicked: page.act("up") }
            Button { iconName: "arrow-down"; text: qsTr("batch_joiner.btn_move_down"); enabled: page.chosen >= 0 && page.chosen < page.files.length - 1; onClicked: page.act("down") }
            Button { iconName: "trash-2"; text: qsTr("batch_joiner.btn_remove"); enabled: page.chosen >= 0; onClicked: page.act("remove") }
            Button { iconName: "list-x"; text: qsTr("batch_joiner.btn_clear_all"); enabled: page.files.length > 0; onClicked: page.act("clear") }
            Button { iconName: "arrow-down-a-z"; text: qsTr("batch_joiner.sort_by_name"); onClicked: page.act("name") }
            Button { iconName: "calendar-clock"; text: qsTr("batch_joiner.sort_by_date"); onClicked: page.act("date") }
        }
    }

    Section {
        iconName: "settings-2"
        title: qsTr("section.output_options")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s5
            Check { text: qsTr("batch_joiner.opt_reencode"); variable: page.vars.reencode_var }
            Check { text: qsTr("batch_joiner.chapter_per_clip"); variable: page.vars.chapters_var }
            Check {
                text: qsTr("batch_joiner.even_volume"); variable: page.vars.level_var
                B.ToolTip.visible: hovered
                B.ToolTip.text: qsTr("batch_joiner.even_volume_tip")
                B.ToolTip.delay: 600
            }
        }
        GridLayout {
            visible: page.vars.reencode_var.value
            Layout.fillWidth: true
            columns: 4
            columnSpacing: Ui.s3
            rowSpacing: Ui.s2
            Label { text: qsTr("common.resolution") }
            Choice { variable: page.vars.res_var; model: page.resChoices }
            Label { text: qsTr("batch_joiner.lbl_fps") }
            Choice { variable: page.vars.fps_var; model: page.fpsChoices }
            Label { text: qsTr("common.crf") }
            Field { variable: page.vars.crf_var; implicitWidth: 70; mono: true }
            Label { text: qsTr("batch_joiner.lbl_audio") }
            Choice { variable: page.vars.audio_var; model: page.audioChoices }
        }
    }

    OutputSection { box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("batch_joiner.btn_join"); iconName: "link" }
    LogView { Layout.fillWidth: true; log: page.log }
}
