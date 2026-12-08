import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Quick Trimmer: keep (or cut out) a part of a video - to the frame, or losslessly.
PageView {
    id: root
    subtitle: qsTr("trimmer.subtitle")
    readonly property bool loaded: page.parts.timeline.length > 0
    readonly property bool copy: page.vars._copy_mode.value
    readonly property bool cutOut: page.vars._cut_out.value

    Connections {
        target: root.page
        function onSelectionPlay(start, end) { pv.playRange(start, end) }
    }

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
    }

    Section {
        iconName: "scissors"
        title: qsTr("splitter.timeline_section")
        ClipPreview {
            id: pv
            owner: root.page
            preview: page.parts.preview
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(440, width * 9 / 16)
        }
        CutBar {
            range: page.parts.timeline
            ticks: page.keyframeTimes
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            enabled: root.loaded
            Button {
                iconName: "flag-triangle-right"
                text: qsTr("cutting.set_in_here")
                onClicked: page.markHere("start")
            }
            Button {
                iconName: "flag-triangle-left"
                text: qsTr("cutting.set_out_here")
                onClicked: page.markHere("end")
            }
            Button {
                kind: "primary"
                iconName: pv.playing ? "square" : "play"
                text: pv.playing ? qsTr("btn.stop") : qsTr("cutting.play_selection")
                B.ToolTip.text: qsTr("cutting.play_selection_tip")
                onClicked: pv.playing ? pv.stop() : page.playSelection()
            }
        }
    }

    Section {
        iconName: "brackets"
        title: qsTr("trimmer.clip_boundaries_section")
        FormRow {
            label: qsTr("trimmer.keep_from_label")
            labelWidth: 150
            MarkField {
                moment: page.parts.start_mark
                hereTip: qsTr("cutting.set_in_here")
                onCommitted: page.applyTyped("start")
                onNudged: function(n) { page.nudge("start", n) }
                onHere: page.markHere("start")
            }
            Hint { text: qsTr("cutting.start_mark_hint"); Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("trimmer.keep_until_label")
            labelWidth: 150
            MarkField {
                moment: page.parts.end_mark
                hereTip: qsTr("cutting.set_out_here")
                onCommitted: page.applyTyped("end")
                onNudged: function(n) { page.nudge("end", n) }
                onHere: page.markHere("end")
            }
            Hint { text: qsTr("cutting.end_mark_hint"); Layout.fillWidth: true }
        }
        Label {
            text: page.lengthText
            color: Skin.c.accent
            font.family: Ui.mono
            font.weight: Font.DemiBold
            visible: root.loaded
        }
    }

    Section {
        iconName: "settings-2"
        title: qsTr("section.export_options")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s4
            Radio { text: qsTr("trimmer.keep_selection"); variable: page.vars._cut_out; value: false }
            Radio { text: qsTr("trimmer.cut_selection_out"); variable: page.vars._cut_out; value: true }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s3
            Check {
                text: qsTr("trimmer.stream_copy_checkbox")
                variable: page.vars._copy_mode
                enabled: !root.cutOut
                Layout.fillWidth: true
            }
            Button {
                visible: root.copy
                iconName: "arrow-left-to-line"
                text: qsTr("trimmer.snap_to_keyframe")
                B.ToolTip.text: qsTr("trimmer.snap_to_keyframe_tip")
                onClicked: page.snapStart()
            }
        }
        Hint {
            visible: root.copy
            text: qsTr("trimmer.snap_to_keyframe_tip")
            Layout.fillWidth: true
        }
        GridLayout {
            visible: !root.copy
            Layout.fillWidth: true
            columns: 3
            columnSpacing: Ui.s3
            rowSpacing: Ui.s2
            Label { text: qsTr("common.crf") }
            Field { variable: page.vars._crf_var; implicitWidth: 70; mono: true }
            Hint { text: qsTr("trimmer.crf_hint"); Layout.fillWidth: true }
            Label { text: qsTr("trimmer.fade_s") }
            Field { variable: page.vars._fade_var; implicitWidth: 70; mono: true }
            Hint { text: qsTr("trimmer.fade_hint"); Layout.fillWidth: true }
        }
    }

    OutputSection { box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("trimmer.export_button"); iconName: "scissors" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
