import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Beat Sync Cutter: a music montage whose cuts land on the beat.
PageView {
    id: root
    subtitle: qsTr("toolinfo.beat_sync")

    Section {
        FileRow { box: page.parts.music_row; label: qsTr("beat_sync.music") }
    }

    Section {
        iconName: "drum"
        title: qsTr("beat_sync.beats")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s4
            Radio { text: qsTr("beat_sync.beat_grid_steady_tempo"); variable: page.vars.mode_var; value: "grid" }
            Radio { text: qsTr("beat_sync.every_hit"); variable: page.vars.mode_var; value: "hits" }
            Slider {
                width: 260
                label: qsTr("beat_sync.lbl_sensitivity")
                variable: page.vars.sens_var; from: 0.05; to: 0.95; step: 0.05
                enabled: page.vars.mode_var.value === "hits"
                opacity: enabled ? 1 : 0.5
            }
        }
        Label { text: page.status; color: Skin.c.accent; font.family: Ui.mono }
        BeatStrip { strip: page.strip; Layout.fillWidth: true }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Label { text: qsTr("beat_sync.cut_every") }
            Choice { variable: page.vars.every_var; model: page.everyChoices; implicitWidth: 90 }
            Label { text: qsTr("beat_sync.beats_word") }
            Item { Layout.fillWidth: true }
            Button { iconName: "save"; text: qsTr("beat_sync.save_beat_times"); onClicked: page.act("save") }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Label { text: qsTr("beat_sync.use_the_song_from"); height: Ui.control; wrapMode: Text.NoWrap }
            SpanFields { span: page.parts.song_part }
            Check { text: qsTr("beat_sync.fade_music_out"); variable: page.vars.fade_var; height: Ui.control }
        }
    }

    Section {
        iconName: "list-video"
        title: qsTr("beat_sync.clips")
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 170
            radius: Ui.radiusSmall
            color: Skin.c.field
            border.color: Skin.c.line
            ListView {
                anchors.fill: parent
                anchors.margins: 1
                clip: true
                model: page.clipRows
                B.ScrollBar.vertical: B.ScrollBar {}
                delegate: Rectangle {
                    id: row
                    required property var modelData
                    required property int index
                    width: ListView.view.width
                    height: 32
                    color: index === page.chosen ? Skin.c.accentSoft : "transparent"
                    TapHandler { onTapped: page.choose(row.index) }
                    Label { anchors.fill: parent; anchors.leftMargin: Ui.s3; text: row.modelData; elide: Text.ElideMiddle; wrapMode: Text.NoWrap }
                }
            }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { iconName: "plus"; text: qsTr("beat_sync.add_clips"); onClicked: page.act("add") }
            Button { iconName: "trash-2"; text: qsTr("beat_sync.remove"); enabled: page.chosen >= 0; onClicked: page.act("remove") }
            Button { iconName: "list-x"; text: qsTr("beat_sync.clear"); enabled: page.clipRows.length > 0; onClicked: page.act("clear") }
        }
        FormRow {
            label: qsTr("beat_sync.order")
            Choice { variable: page.vars.order_var; model: page.orderChoices; Layout.fillWidth: true; Layout.preferredWidth: 200 }
        }
        FormRow {
            label: qsTr("hard_subber.size_label")
            Choice { variable: page.vars.size_var; model: page.sizeChoices }
        }
        FormRow {
            label: qsTr("beat_sync.on_each_cut")
            Choice { variable: page.vars.accent_var; model: page.accentChoices }
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("beat_sync.build_montage"); iconName: "drum" }
    LogView { Layout.fillWidth: true; log: page.log }
}
