import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// Frame Extractor: stills, a frame every few seconds, scene starts, a contact sheet.
PageView {
    id: root
    subtitle: qsTr("frame_extractor.subtitle")
    readonly property string mode: page.vars.mode_var.value

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        Preview {
            preview: page.parts.preview
            controls: false
            Layout.fillWidth: true
            Layout.preferredHeight: Math.round(width * 9 / 16)
            Layout.maximumHeight: 400
        }
        RowLayout {
            id: scrub
            Layout.fillWidth: true
            spacing: 2
            Keys.onPressed: function(e) {
                var big = (e.modifiers & Qt.ShiftModifier) !== 0
                if (e.key === Qt.Key_Comma || e.key === Qt.Key_Less) { page.stepBy(big ? 0 : -1, big ? -1 : 0); e.accepted = true }
                else if (e.key === Qt.Key_Period || e.key === Qt.Key_Greater) { page.stepBy(big ? 0 : 1, big ? 1 : 0); e.accepted = true }
            }
            Slider {
                Layout.fillWidth: true
                variable: page.vars.pos_var
                from: 0
                to: Math.max(0.01, page.parts.preview.length)
                step: 0.01
            }
            Button { kind: "ghost"; small: true; iconName: "chevrons-left"; B.ToolTip.text: qsTr("hotkeys.action.tools.back"); onClicked: page.stepBy(0, -1) }
            Button { kind: "ghost"; small: true; iconName: "chevron-left"; B.ToolTip.text: qsTr("hotkeys.action.tools.frame_back"); onClicked: page.stepBy(-1, 0) }
            Button { kind: "ghost"; small: true; iconName: "chevron-right"; B.ToolTip.text: qsTr("hotkeys.action.tools.frame_forward"); onClicked: page.stepBy(1, 0) }
            Button { kind: "ghost"; small: true; iconName: "chevrons-right"; B.ToolTip.text: qsTr("hotkeys.action.tools.forward"); onClicked: page.stepBy(0, 1) }
        }
    }

    Section {
        iconName: "images"
        title: qsTr("extractor.extract")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s4
            Repeater {
                model: page.modeChoices
                delegate: Radio {
                    required property var modelData
                    text: modelData.text
                    value: modelData.value
                    variable: page.vars.mode_var
                }
            }
        }

        // this frame
        RowLayout {
            visible: root.mode === "single"
            Layout.fillWidth: true
            spacing: Ui.s2
            Label { text: qsTr("frame_extractor.time") }
            MomentField { moment: page.parts.moment; fieldWidth: 130 }
            Hint { text: qsTr("frame_extractor.follows_the_slider_type_m_ss_ms"); Layout.fillWidth: true }
        }
        Check {
            visible: root.mode === "single"
            text: qsTr("frame_extractor.sharpest")
            variable: page.vars.sharp_var
            B.ToolTip.text: qsTr("frame_extractor.sharpest_tip")
            B.ToolTip.visible: hovered
            B.ToolTip.delay: 600
        }

        // every N seconds
        Flow {
            visible: root.mode === "interval"
            Layout.fillWidth: true
            spacing: Ui.s2
            Label { text: qsTr("frame_extractor.every_s"); height: Ui.control }
            Field { variable: page.vars.every_var; implicitWidth: 70; mono: true }
            Item { width: Ui.s3; height: 1 }
            Label { text: qsTr("frame_extractor.from"); height: Ui.control }
            SpanFields { span: page.parts.part }
        }

        // scene starts
        RowLayout {
            visible: root.mode === "scenes"
            Layout.fillWidth: true
            spacing: Ui.s3
            Slider {
                Layout.fillWidth: true
                label: qsTr("scene_detect.sensitivity_label")
                variable: page.vars.scene_var; from: 0.05; to: 0.8; step: 0.05
            }
            Label { text: qsTr("frame_extractor.lower_more_scenes_min_scene_s") }
            Field { variable: page.vars.min_scene_var; implicitWidth: 60; mono: true }
        }

        // contact sheet
        Flow {
            visible: root.mode === "sheet"
            Layout.fillWidth: true
            spacing: Ui.s2
            Label { text: qsTr("frame_extractor.columns_2"); height: Ui.control }
            Field { variable: page.vars.cols_var; implicitWidth: 60; mono: true }
            Label { text: qsTr("frame_extractor.rows_2"); height: Ui.control }
            Field { variable: page.vars.rows_var; implicitWidth: 60; mono: true }
            Label { text: qsTr("frame_extractor.thumb_width_2"); height: Ui.control }
            Field { variable: page.vars.tile_w_var; implicitWidth: 70; mono: true }
            Check { text: qsTr("frame_extractor.timestamps"); variable: page.vars.stamp_var; height: Ui.control }
        }
    }

    Section {
        iconName: "file-output"
        title: qsTr("common.output")
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s4
            FormRow {
                Layout.fillWidth: false
                label: qsTr("common.format")
                labelWidth: 150
                Choice { variable: page.vars.fmt_var; model: page.formatChoices }
            }
            Slider {
                Layout.fillWidth: true
                label: qsTr("frame_extractor.quality_1_100")
                variable: page.vars.quality_var; from: 1; to: 100; step: 1
            }
        }
        RowLayout {
            Layout.fillWidth: true
            FileRow { box: page.parts.folder_row; label: qsTr("frame_extractor.save_to_folder"); browseText: qsTr("btn.choose") }
            Button { kind: "ghost"; iconName: "folder-open"; text: qsTr("common.open_folder"); onClicked: page.openSaveFolder() }
        }
    }

    RenderButton { page: root.page; text: qsTr("frame_extractor.extract_button"); iconName: "images"; showFolder: false }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
