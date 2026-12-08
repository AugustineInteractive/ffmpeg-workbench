import QtQuick
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Clip Looper: a moment repeated - loops, stutters, speed-ups and echoes.
PageView {
    id: root
    subtitle: qsTr("toolinfo.clip_looper")
    readonly property string mode: page.vars.mode_var.value
    readonly property bool loaded: page.parts.timeline.length > 0

    Connections {
        target: root.page
        function onSectionPlay(start, end) { pv.playRange(start, end) }
    }

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        ClipPreview {
            id: pv
            owner: root.page
            preview: page.parts.preview
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(380, width * 9 / 16)
        }
        CutBar { range: page.parts.timeline; barHeight: 72 }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            enabled: root.loaded
            Button { iconName: "flag-triangle-right"; text: qsTr("clip_looper.set_start"); onClicked: page.markIn() }
            Button { iconName: "flag-triangle-left"; text: qsTr("clip_looper.set_end"); onClicked: page.markOut() }
            Button {
                iconName: pv.playing ? "square" : "play"
                text: pv.playing ? qsTr("btn.stop") : qsTr("cutting.play_section")
                onClicked: pv.playing ? pv.stop() : page.playSection()
            }
        }
    }

    Section {
        iconName: "repeat"
        title: qsTr("clip_looper.loop")
        Repeater {
            model: page.modeChoices
            delegate: RowLayout {
                required property var modelData
                Layout.fillWidth: true
                spacing: Ui.s3
                Radio {
                    text: modelData.text
                    variable: page.vars.mode_var
                    value: modelData.value
                    Layout.preferredWidth: 200
                }
                Hint { text: modelData.blurb; Layout.fillWidth: true }
            }
        }
        FormRow {
            label: qsTr("reverser.section_from")
            labelWidth: 200
            SpanFields { span: page.parts.section }
        }
        FormRow {
            label: qsTr("clip_looper.repeats")
            labelWidth: 200
            Field { variable: page.vars.count_var; implicitWidth: 70; mono: true }
        }
        FormRow {
            visible: root.mode === "stutter"
            label: qsTr("clip_looper.stutter_slice_s")
            labelWidth: 200
            Field { variable: page.vars.slice_var; implicitWidth: 70; mono: true }
        }
        FormRow {
            visible: root.mode === "accel"
            label: qsTr("clip_looper.speed_up_per_repeat")
            labelWidth: 200
            Field { variable: page.vars.factor_var; implicitWidth: 70; mono: true }
        }
        FormRow {
            visible: root.mode === "simple" || root.mode === "stutter"
            label: qsTr("clip_looper.fill_label")
            labelWidth: 200
            Field { variable: page.vars.fill_var; implicitWidth: 70; mono: true }
            Hint { text: qsTr("clip_looper.fill_hint"); Layout.fillWidth: true }
        }
        Check { text: qsTr("clip_looper.keep_the_rest_of_the_clip_before"); variable: page.vars.context_var }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("clip_looper.create"); iconName: "repeat" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
