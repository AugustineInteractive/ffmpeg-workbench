import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Waveform Editor: parts of the sound muted, boosted, ducked or bleeped by sight.
PageView {
    id: root
    subtitle: qsTr("waveform.subtitle")
    readonly property var view: page ? page.parts.view : null
    readonly property var info: page ? page.parts.info_note : null
    function colourOf(action) {
        return action === "mute" ? Skin.c.bad : action === "boost" ? Skin.c.ok
             : action === "duck" ? Skin.c.warn : Skin.c.pink
    }

    Section {
        iconName: "files"
        title: qsTr("common.files")
        FileRow { box: page.parts.src_row; label: qsTr("common.source_file") }
    }

    Section {
        iconName: "audio-waveform"
        title: qsTr("waveform.mark_info_section")
        RowLayout {
            Layout.fillWidth: true
            Hint { text: root.info ? root.info.text : ""; font.family: Ui.mono; Layout.fillWidth: true }
            Button { small: true; kind: "ghost"; iconName: "zoom-in"; text: qsTr("waveform.zoom_to_selection"); onClicked: root.view.zoomSel() }
            Button { small: true; kind: "ghost"; iconName: "zoom-out"; text: qsTr("waveform.show_all"); onClicked: root.view.zoomAll() }
        }
        WaveCanvas {
            view: root.view
            Layout.fillWidth: true
            Layout.preferredHeight: 200
        }
        Hint { text: qsTr("waveform.drag_to_select_click_in_shift_click"); Layout.fillWidth: true }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s3
            RowLayout {
                spacing: Ui.s2
                Rectangle { width: 10; height: 10; radius: 5; color: Skin.c.ok }
                Label { text: qsTr("waveform.in_label") }
                Field { id: fin; variable: page.vars._in_var; mono: true; implicitWidth: 110; onEditingFinished: page.typedMarks() }
            }
            RowLayout {
                spacing: Ui.s2
                Rectangle { width: 10; height: 10; radius: 5; color: Skin.c.bad }
                Label { text: qsTr("waveform.out_label") }
                Field { variable: page.vars._out_var_t; mono: true; implicitWidth: 110; onEditingFinished: page.typedMarks() }
            }
            RowLayout {
                spacing: Ui.s2
                Label { text: qsTr("waveform.selection_label") }
                Text { text: page.selection; color: Skin.c.accent; font.family: Ui.mono; font.pixelSize: Ui.text }
            }
            Button { text: qsTr("waveform.play_selection"); iconName: "play"; onClicked: page.playSelection() }
        }
    }

    Section {
        iconName: "wand-sparkles"
        title: qsTr("waveform.region_actions_section")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Repeater {
                model: [
                    { key: "mute", text: qsTr("waveform.mute_button"), icon: "volume-x" },
                    { key: "boost", text: qsTr("waveform.boost_button"), icon: "volume-2" },
                    { key: "duck", text: qsTr("waveform.duck_button"), icon: "volume-1" },
                    { key: "bleep", text: qsTr("waveform.bleep_button"), icon: "audio-lines" }
                ]
                delegate: Button {
                    id: act
                    required property var modelData
                    text: modelData.text
                    iconName: modelData.icon
                    onClicked: page.addRegion(modelData.key)
                    Rectangle {
                        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                        anchors.margins: 3
                        height: 3; radius: 1.5
                        color: root.colourOf(act.modelData.key)
                    }
                }
            }
            RowLayout {
                spacing: Ui.s2
                Label { text: qsTr("waveform.amount_label") }
                Field { variable: page.vars._vol_adj; mono: true; implicitWidth: 64 }
                Hint { text: qsTr("waveform.db_label") }
            }
        }
    }

    Section {
        iconName: "list"
        title: qsTr("waveform.applied_regions_section")
        Repeater {
            model: page.regionLines
            delegate: Rectangle {
                required property var modelData
                required property int index
                Layout.fillWidth: true
                implicitHeight: 34
                radius: Ui.radiusSmall
                color: Skin.c.raised
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: Ui.s3
                    anchors.rightMargin: 4
                    Rectangle { width: 10; height: 10; radius: 5; color: root.colourOf(root.view && root.view.regionSpans[index] ? root.view.regionSpans[index].action : "") }
                    Label { text: modelData; font.family: Ui.mono; Layout.fillWidth: true; wrapMode: Text.NoWrap; elide: Text.ElideRight }
                    Button { kind: "ghost"; small: true; iconName: "trash-2"; B.ToolTip.text: qsTr("waveform.remove_region"); onClicked: page.removeRegion(index) }
                }
            }
        }
        Hint { visible: page.regionLines.length === 0; text: qsTr("waveform.no_regions_message") }
        Button { visible: page.regionLines.length > 0; text: qsTr("waveform.clear_all"); iconName: "trash"; small: true; onClicked: page.clearRegions() }
    }

    Section {
        iconName: "file-output"
        title: qsTr("section.output")
        RowLayout {
            spacing: Ui.s4
            Radio { text: qsTr("waveform.export_video_option"); value: "video"; variable: page.vars._export_mode }
            Radio { text: qsTr("waveform.export_audio_option"); value: "audio"; variable: page.vars._export_mode }
        }
        OutputRow { box: page.parts.out_row }
    }
    RenderButton { page: root.page; text: qsTr("waveform.apply_button"); iconName: "audio-waveform" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
