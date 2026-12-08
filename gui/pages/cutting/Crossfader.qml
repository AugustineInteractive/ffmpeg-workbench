import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Crossfader: clips joined with smooth transitions and crossfaded sound.
PageView {
    id: root
    subtitle: qsTr("crossfader.join_clips_with_smooth_transitions")
    readonly property bool perClip: page.vars.per_clip_trans.value

    Connections {
        target: root.page
        function onPreviewReady() { previewBox.visible = true; pv.playRange(0, pv.preview.length) }
    }

    Section {
        iconName: "clapperboard"
        title: qsTr("section.clips")
        Repeater {
            model: page.rows
            delegate: Rectangle {
                id: row
                required property var modelData
                required property int index
                Layout.fillWidth: true
                implicitHeight: col.implicitHeight + Ui.s2 * 2
                radius: Ui.radiusSmall
                color: drop.containsDrag ? Skin.c.accentSoft : Skin.c.raised
                border.color: drop.containsDrag ? Skin.c.focus : Skin.c.line
                DropArea {
                    id: drop
                    anchors.fill: parent
                    onDropped: function(e) {
                        if (!e.hasUrls) return
                        root.page.dropOn(row.modelData, e.urls)
                        e.acceptProposedAction()
                    }
                }
                ColumnLayout {
                    id: col
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.margins: Ui.s2
                    spacing: 2
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: Ui.s2
                        Label { text: row.modelData.number; color: Skin.c.accent; font.weight: Font.Bold; Layout.preferredWidth: 22 }
                        Field {
                            variable: row.modelData.pathVar
                            Layout.fillWidth: true
                            placeholderText: qsTr("files.drop_or_browse")
                            onEditingFinished: root.page.rowAct(row.modelData, "typed")
                        }
                        Button { iconName: "folder-open"; onClicked: root.page.rowAct(row.modelData, "browse"); B.ToolTip.text: qsTr("btn.browse") }
                        Choice {
                            visible: root.perClip && row.index > 0
                            variable: row.modelData.transVar
                            model: page.transitionChoices
                            implicitWidth: 150
                        }
                        Button { kind: "ghost"; small: true; iconName: "arrow-up"; enabled: row.index > 0; onClicked: root.page.rowAct(row.modelData, "up") }
                        Button { kind: "ghost"; small: true; iconName: "arrow-down"; enabled: row.index < page.rows.length - 1; onClicked: root.page.rowAct(row.modelData, "down") }
                        Button { kind: "ghost"; small: true; iconName: "x"; onClicked: root.page.rowAct(row.modelData, "remove"); B.ToolTip.text: qsTr("btn.remove") }
                    }
                    Hint {
                        text: row.modelData.note
                        color: row.modelData.bad ? Skin.c.bad : Skin.c.textDim
                        Layout.leftMargin: 22 + Ui.s2
                        Layout.fillWidth: true
                    }
                }
            }
        }
        RowLayout {
            spacing: Ui.s2
            Button { iconName: "plus"; text: qsTr("crossfader.add_clip"); enabled: page.rows.length < page.maxClips; onClicked: page.act("add") }
            Button { iconName: "files"; text: qsTr("crossfader.add_many"); onClicked: page.act("many") }
            Hint { text: Ui.fmt(qsTr("crossfader.max_clips"), { n: page.maxClips }) }
        }
    }

    Section {
        iconName: "blend"
        title: qsTr("section.transition")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Label { text: qsTr("gif_maker.duration_label"); height: Ui.control; wrapMode: Text.NoWrap }
            Field { variable: page.vars.trans_dur_var; implicitWidth: 70; mono: true }
            Label { text: qsTr("crossfader.video_type"); height: Ui.control; wrapMode: Text.NoWrap; leftPadding: Ui.s3 }
            Choice { variable: page.vars.trans_type_var; model: page.transitionChoices; implicitWidth: 170 }
            Button { iconName: "dices"; text: qsTr("common.surprise_me"); onClicked: page.act("surprise") }
            Label { text: qsTr("crossfader.audio_curve"); height: Ui.control; wrapMode: Text.NoWrap; leftPadding: Ui.s3 }
            Choice { variable: page.vars.audio_curve_var; model: page.curveChoices; implicitWidth: 100 }
        }
        Check { text: qsTr("crossfader.use_different_transition_for_each_clip_pair"); variable: page.vars.per_clip_trans }
        FormRow {
            label: qsTr("crossfader.behavior")
            labelWidth: 140
            ColumnLayout {
                Layout.fillWidth: true
                Radio { text: qsTr("crossfader.overlap_standard_merges_action_consumes_time"); variable: page.vars.trans_behavior_var; value: "overlap"; Layout.fillWidth: true }
                Radio { text: qsTr("crossfader.freeze_frame_preserves_action_freezes_video_at_c"); variable: page.vars.trans_behavior_var; value: "freeze"; Layout.fillWidth: true }
            }
        }
        FormRow {
            label: qsTr("crossfader.fade_ends")
            labelWidth: 140
            Field { variable: page.transitionEnds; implicitWidth: 70; mono: true }
            Hint { text: qsTr("crossfader.fade_ends_hint"); Layout.fillWidth: true }
        }
    }

    Section {
        iconName: "settings-2"
        title: qsTr("section.encoding")
        EncoderBox { encoder: page.parts.encoder }
        RowLayout {
            spacing: Ui.s4
            Label { text: qsTr("crossfader.audio") }
            Repeater {
                model: page.audioChoices
                delegate: Radio { required property var modelData; text: modelData; variable: page.vars.audio_var; value: modelData }
            }
        }
    }

    OutputSection { box: page.parts.out_row; label: qsTr("crossfader.output_file") }

    Section {
        id: previewBox
        visible: false
        iconName: "eye"
        title: qsTr("crossfader.preview_button")
        ClipPreview {
            id: pv
            owner: root.page
            preview: page.parts.preview
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(360, width * 9 / 16)
        }
    }

    Label {
        visible: text !== ""
        text: page.summary
        color: page.problem ? Skin.c.warn : Skin.c.accent
        Layout.fillWidth: true
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: Ui.s3
        RenderButton { page: root.page; text: qsTr("crossfader.render_crossfade"); iconName: "blend"; enabled: root.page.ready; Layout.fillWidth: false }
        RenderButton {
            job: root.page.parts.preview_job
            text: qsTr("crossfader.preview_button")
            iconName: "eye"
            showFolder: false
            enabled: root.page.ready
            onClicked: root.page.act("preview")
        }
    }
    LogView { Layout.fillWidth: true; log: page.log; lines: 8 }
}
