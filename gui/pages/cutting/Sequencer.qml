import QtQuick
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Multi-Clip Sequencer: clips lined up, each trimmed, joined into one.
PageView {
    id: root
    subtitle: qsTr("toolinfo.sequencer")
    readonly property bool hasChosen: page.chosen >= 0

    Connections {
        target: root.page
        function onClipPlay(start, end) { pv.playRange(start, end) }
    }

    Section {
        iconName: "list-video"
        title: qsTr("beat_sync.clips")
        RowLayout {
            Layout.fillWidth: true
            visible: page.rows.length > 0
            spacing: Ui.s2
            Hint { text: "#"; Layout.preferredWidth: 28 }
            Hint { text: qsTr("sequencer.col_clip"); Layout.fillWidth: true }
            Hint { text: qsTr("sequencer.in"); Layout.preferredWidth: 100 }
            Hint { text: qsTr("sequencer.out"); Layout.preferredWidth: 100 }
            Hint { text: qsTr("sequencer.col_length"); Layout.preferredWidth: 70 }
        }
        Repeater {
            model: page.rows
            delegate: Rectangle {
                id: row
                required property var modelData
                required property int index
                readonly property bool chosen: index === page.chosen
                Layout.fillWidth: true
                implicitHeight: 36
                radius: Ui.radiusSmall
                color: chosen ? Skin.c.accentSoft : (hov.hovered ? Skin.c.cardHover : Skin.c.raised)
                border.width: chosen ? 2 : 1
                border.color: chosen ? Skin.c.accent : Skin.c.line
                HoverHandler { id: hov }
                TapHandler { onTapped: page.choose(row.index) }
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: Ui.s2
                    anchors.rightMargin: Ui.s2
                    spacing: Ui.s2
                    Label { text: row.index + 1; dim: true; font.family: Ui.mono; Layout.preferredWidth: 28 }
                    Label { text: row.modelData.name; elide: Text.ElideMiddle; wrapMode: Text.NoWrap; Layout.fillWidth: true }
                    Label { text: row.modelData.start; font.family: Ui.mono; Layout.preferredWidth: 100 }
                    Label { text: row.modelData.end; font.family: Ui.mono; Layout.preferredWidth: 100 }
                    Label { text: row.modelData.length; dim: true; font.family: Ui.mono; Layout.preferredWidth: 70 }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { iconName: "plus"; text: qsTr("sequencer.add"); onClicked: page.act("add") }
            Button { iconName: "arrow-up"; enabled: page.chosen > 0; onClicked: page.act("up") }
            Button { iconName: "arrow-down"; enabled: root.hasChosen && page.chosen < page.rows.length - 1; onClicked: page.act("down") }
            Button { iconName: "trash-2"; text: qsTr("sequencer.remove"); enabled: root.hasChosen; onClicked: page.act("remove") }
            Button { iconName: "list-x"; text: qsTr("sequencer.clear"); enabled: page.rows.length > 0; onClicked: page.act("clear") }
            Item { Layout.fillWidth: true }
            Label { text: page.totalText; color: Skin.c.accent; font.family: Ui.mono }
        }
    }

    Section {
        iconName: "scissors"
        title: qsTr("splitter.timeline_section")
        visible: root.hasChosen
        ClipPreview {
            id: pv
            owner: root.page
            preview: page.parts.preview
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(340, width * 9 / 16)
        }
        CutBar { range: page.parts.timeline }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Label { text: qsTr("sequencer.in"); height: Ui.control; wrapMode: Text.NoWrap }
            SpanFields { span: page.parts.trim }
            Button {
                iconName: pv.playing ? "square" : "play"
                text: pv.playing ? qsTr("btn.stop") : qsTr("cutting.play_clip")
                onClicked: pv.playing ? pv.stop() : page.act("play")
            }
            Button { kind: "primary"; iconName: "check"; text: qsTr("sequencer.apply_trim"); onClicked: page.act("apply") }
        }
    }

    Section {
        iconName: "link"
        title: qsTr("sequencer.join")
        FormRow {
            label: qsTr("hard_subber.size_label")
            Choice { variable: page.vars.size_var; model: page.sizeChoices; enabled: !page.vars.lossless_var.value }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s4
            Check { text: qsTr("sequencer.lossless_identical_clips_only_trims_move_to"); variable: page.vars.lossless_var }
            Check { text: qsTr("sequencer.chapter_per_clip"); variable: page.vars.chapters_var }
        }
        RowLayout {
            spacing: Ui.s2
            enabled: !page.vars.lossless_var.value
            opacity: enabled ? 1 : 0.5
            Check { text: qsTr("sequencer.dip_to_black"); variable: page.vars.dip_var }
            Field { variable: page.vars.dip_len_var; implicitWidth: 64; mono: true }
            Label { text: qsTr("sequencer.dip_seconds") }
        }
    }

    OutputSection { encoder: page.vars.lossless_var.value ? null : page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("sequencer.join_2"); iconName: "link" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
