import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// The Splicer: parts of several clips, stitched into one.
PageView {
    id: root
    subtitle: qsTr("splicer.subtitle")
    readonly property bool hasChosen: page.chosen >= 0

    Connections {
        target: root.page
        function onSegmentPlay(start, end) { pv.playRange(start, end) }
    }

    Section {
        iconName: "list-video"
        title: qsTr("splicer.segment_queue_section")
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            visible: page.segmentList.length > 0
            Hint { text: "#"; Layout.preferredWidth: 24 }
            Hint { text: qsTr("splicer.column_source"); Layout.fillWidth: true }
            Hint { text: qsTr("splicer.column_start"); Layout.preferredWidth: 110 }
            Hint { text: qsTr("splicer.column_end"); Layout.preferredWidth: 110 }
            Hint { text: qsTr("splicer.column_duration"); Layout.preferredWidth: 80 }
            Item { Layout.preferredWidth: 120 }
        }
        Repeater {
            model: page.segmentList
            delegate: Rectangle {
                id: seg
                required property var modelData
                required property int index
                readonly property bool chosen: index === page.chosen
                Layout.fillWidth: true
                implicitHeight: Ui.control + Ui.s2 * 2
                radius: Ui.radiusSmall
                color: chosen ? Skin.c.accentSoft : Skin.c.raised
                border.width: chosen ? 2 : 1
                border.color: chosen ? Skin.c.accent : Skin.c.line
                TapHandler { onTapped: page.choose(seg.index) }
                RowLayout {
                    anchors.fill: parent
                    anchors.margins: Ui.s2
                    spacing: Ui.s2
                    Label { text: seg.index + 1; Layout.preferredWidth: 24; dim: true; font.family: Ui.mono }
                    Label {
                        text: seg.modelData.name
                        color: Skin.c.accent
                        elide: Text.ElideMiddle
                        wrapMode: Text.NoWrap
                        Layout.fillWidth: true
                    }
                    Field { variable: seg.modelData.startVar; Layout.preferredWidth: 110; mono: true; onActiveFocusChanged: if (activeFocus) page.choose(seg.index) }
                    Field { variable: seg.modelData.endVar; Layout.preferredWidth: 110; mono: true; onActiveFocusChanged: if (activeFocus) page.choose(seg.index) }
                    Label { text: seg.modelData.lengthText; Layout.preferredWidth: 80; dim: true; font.family: Ui.mono }
                    Check { text: qsTr("splicer.include"); variable: seg.modelData.includeVar; Layout.preferredWidth: implicitWidth }
                }
            }
        }
        Column {
            Layout.alignment: Qt.AlignHCenter
            visible: page.segmentList.length === 0
            spacing: Ui.s2
            Icon { anchors.horizontalCenter: parent.horizontalCenter; name: "film"; size: 32; color: Skin.c.textDim }
            Hint { text: qsTr("splicer.no_segments_message") }
        }
        Label { text: page.totalText; color: Skin.c.accent; font.family: Ui.mono }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { iconName: "plus"; text: qsTr("splicer.add_segment_button"); onClicked: page.act("add") }
            Button {
                iconName: "copy-plus"; text: qsTr("cutting.same_clip_again"); enabled: root.hasChosen
                B.ToolTip.text: qsTr("splicer.duplicate_tip")
                onClicked: page.act("again")
            }
            Button { iconName: "arrow-up"; text: qsTr("splicer.move_up_button"); enabled: root.hasChosen; onClicked: page.act("up") }
            Button { iconName: "arrow-down"; text: qsTr("splicer.move_down_button"); enabled: root.hasChosen; onClicked: page.act("down") }
            Button { iconName: "x"; text: qsTr("splicer.remove_selected_button"); enabled: root.hasChosen; onClicked: page.act("remove") }
            Button { iconName: "trash-2"; text: qsTr("splicer.remove_last_button"); enabled: page.segmentList.length > 0; onClicked: page.act("last") }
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
            Layout.preferredHeight: Math.min(360, width * 9 / 16)
        }
        CutBar { range: page.timeline }
        RowLayout {
            Layout.fillWidth: true
            Hint { text: page.vars._tl_pos_var.value; font.family: Ui.mono; Layout.fillWidth: true }
            Button {
                iconName: pv.playing ? "square" : "play"
                text: pv.playing ? qsTr("btn.stop") : qsTr("cutting.play_clip")
                onClicked: pv.playing ? pv.stop() : page.act("play")
            }
        }
    }

    Section {
        iconName: "file-output"
        title: qsTr("section.output")
        RowLayout {
            spacing: Ui.s3
            Check { text: qsTr("splicer.reencode_checkbox"); variable: page.vars.reencode_var }
            Label { text: qsTr("common.crf"); Layout.leftMargin: Ui.s3 }
            Field { variable: page.vars.crf_var; implicitWidth: 64; mono: true; enabled: page.vars.reencode_var.value }
        }
        OutputRow { box: page.parts.out_row }
    }
    RenderButton { page: root.page; text: qsTr("splicer.splice_export_button"); iconName: "link" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 7 }
}
