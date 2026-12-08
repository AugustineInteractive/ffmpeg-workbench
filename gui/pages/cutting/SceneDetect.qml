import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Scene Detector: every cut found, reviewed, then split, listed or chaptered.
PageView {
    id: root
    subtitle: qsTr("scene_detect.find_every_cut_then_split_list_or")
    readonly property bool cuts: page.vars.look_var.value === "cuts"

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
    }

    Section {
        iconName: "scan-search"
        title: qsTr("scene_detect.find_scenes")
        FormRow {
            label: qsTr("scene_detect.look_for")
            Repeater {
                model: page.looks
                delegate: Radio {
                    required property var modelData
                    text: modelData.text
                    variable: page.vars.look_var
                    value: modelData.value
                }
            }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("scene_detect.sensitivity_label")
            Flow {
                Layout.fillWidth: true
                spacing: Ui.s2
                Slider {
                    variable: page.vars.sens_var; from: 0.05; to: 0.8; step: 0.05
                    enabled: root.cuts
                    width: 220
                }
                Label { text: page.minLabel; height: Ui.control; wrapMode: Text.NoWrap; leftPadding: Ui.s3 }
                Field { variable: page.vars.min_var; implicitWidth: 70; mono: true }
            }
        }
        RenderButton {
            job: root.page.parts.detect_job
            text: qsTr("scene_detect.find_scenes")
            iconName: "search"
            showFolder: false
            onClicked: root.page.detect()
        }
    }

    Section {
        iconName: "film"
        title: qsTr("splitter.timeline_section")
        visible: page.parts.preview.source !== ""
        GridLayout {
            Layout.fillWidth: true
            columns: root.width > 1000 ? 2 : 1
            columnSpacing: Ui.s4
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 300
                Layout.preferredWidth: 320
                radius: Ui.radiusSmall
                color: Skin.c.field
                border.color: Skin.c.line
                ListView {
                    anchors.fill: parent
                    anchors.margins: 1
                    clip: true
                    model: page.rows
                    B.ScrollBar.vertical: B.ScrollBar {}
                    header: RowLayout {
                        width: ListView.view.width
                        height: 30
                        spacing: Ui.s2
                        Hint { text: "#"; Layout.preferredWidth: 32; Layout.leftMargin: Ui.s2 }
                        Hint { text: qsTr("splitter.start_label"); Layout.fillWidth: true }
                        Hint { text: qsTr("splitter.end_label"); Layout.fillWidth: true }
                        Hint { text: qsTr("sequencer.col_length"); Layout.preferredWidth: 70 }
                    }
                    delegate: Rectangle {
                        id: row
                        required property var modelData
                        required property int index
                        width: ListView.view.width
                        height: 30
                        color: index === page.chosen ? Skin.c.accentSoft : (hov.hovered ? Skin.c.cardHover : "transparent")
                        HoverHandler { id: hov }
                        TapHandler { onTapped: page.choose(row.index) }
                        RowLayout {
                            anchors.fill: parent
                            spacing: Ui.s2
                            Label { text: row.index + 1; dim: true; font.family: Ui.mono; Layout.preferredWidth: 32; Layout.leftMargin: Ui.s2 }
                            Label { text: row.modelData.start; font.family: Ui.mono; Layout.fillWidth: true }
                            Label { text: row.modelData.end; font.family: Ui.mono; Layout.fillWidth: true }
                            Label { text: row.modelData.length; dim: true; font.family: Ui.mono; Layout.preferredWidth: 70 }
                        }
                    }
                }
            }
            Preview {
                preview: page.parts.preview
                Layout.fillWidth: true
                Layout.preferredHeight: 300
            }
        }
        CutBar { range: page.parts.timeline; bands: page.bands; barHeight: 64 }
    }

    Section {
        iconName: "scissors"
        title: qsTr("scene_detect.use_the_scenes")
        Check { text: qsTr("scene_detect.lossless_split_fast_but_each_cut_moves"); variable: page.vars.lossless_var }
        Loader {
            Layout.fillWidth: true
            active: !page.vars.lossless_var.value
            visible: active
            sourceComponent: EncoderBox { encoder: page.parts.encoder }
        }
        FileRow { box: page.parts.dir_row; label: qsTr("scene_detect.save_files_to") }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { iconName: "bookmark"; text: qsTr("scene_detect.add_as_chapters"); onClicked: page.act("chapters") }
            Button { iconName: "file-spreadsheet"; text: qsTr("scene_detect.save_list_csv"); onClicked: page.act("csv") }
            Button { iconName: "clapperboard"; text: qsTr("scene_detect.save_edl"); onClicked: page.act("edl") }
            Button { iconName: "images"; text: qsTr("scene_detect.save_stills"); onClicked: page.act("stills") }
        }
    }

    RenderButton { page: root.page; text: qsTr("scene_detect.split_into_scenes"); iconName: "scissors" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
