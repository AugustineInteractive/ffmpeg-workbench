import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Transition Studio: one cut between two clips, any of FFmpeg's transitions.
PageView {
    id: root
    subtitle: qsTr("toolinfo.transitions")

    Section {
        iconName: "files"
        title: qsTr("section.input_clips")
        FileRow { box: page.parts.a_row; label: qsTr("transitions.first_clip_a"); labelWidth: 160 }
        FileRow { box: page.parts.b_row; label: qsTr("transitions.second_clip_b"); labelWidth: 160 }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Label { text: qsTr("transitions.a_until"); height: Ui.control }
            MomentField { moment: page.parts.a_until }
            Label { text: qsTr("transitions.b_from"); height: Ui.control }
            MomentField { moment: page.parts.b_from }
            Hint { text: qsTr("transitions.cut_hint"); height: Ui.control; verticalAlignment: Text.AlignVCenter }
        }
    }

    Section {
        iconName: "blend"
        title: qsTr("transitions.transition").trim()
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Repeater {
                model: page.familyChoices
                delegate: Button {
                    required property string modelData
                    text: modelData
                    kind: page.vars.family_var.value === modelData ? "primary" : "normal"
                    onClicked: page.vars.family_var.value = modelData
                }
            }
        }
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: grid.implicitHeight + Ui.s3 * 2
            radius: Ui.radiusSmall
            color: Skin.c.field
            border.color: Skin.c.line
            Flow {
                id: grid
                anchors.fill: parent
                anchors.margins: Ui.s3
                spacing: Ui.s2
                Repeater {
                    model: page.transitions
                    delegate: Button {
                        required property string modelData
                        required property int index
                        small: true
                        text: modelData
                        kind: page.chosen === index ? "primary" : "normal"
                        onClicked: page.choose(index)
                    }
                }
            }
        }
        FormRow {
            label: qsTr("gif_maker.length_s"); labelWidth: 120
            Field { variable: page.vars.dur_var; implicitWidth: 80; mono: true }
            Repeater {
                model: page.lengths
                delegate: Button {
                    required property string modelData
                    small: true
                    text: modelData
                    kind: page.vars.dur_var.value === modelData ? "primary" : "ghost"
                    onClicked: page.vars.dur_var.value = modelData
                }
            }
            Item { Layout.fillWidth: true }
        }
        Check { text: qsTr("transitions.hold_the_end_of_a_start_of"); variable: page.vars.freeze_var; Layout.fillWidth: true }
        FormRow {
            label: qsTr("transitions.sound"); labelWidth: 120
            Radio { text: qsTr("transitions.sound_crossfade"); variable: page.vars.audio_var; value: "normal" }
            Radio { text: qsTr("transitions.sound_none"); variable: page.vars.audio_var; value: "none" }
            Label { text: qsTr("transitions.curve").trim(); Layout.leftMargin: Ui.s4 }
            Choice { variable: page.vars.curve_var; model: page.curveChoices; enabled: page.vars.audio_var.value === "normal" }
            Item { Layout.fillWidth: true }
        }
    }

    Section {
        iconName: "play"
        title: qsTr("transitions.preview_the_cut")
        Button {
            iconName: page.making ? "loader" : "play"
            text: page.making ? qsTr("contact_sheet.making_the_preview") : qsTr("transitions.preview_the_cut")
            enabled: !page.making
            onClicked: page.preview()
        }
        Preview {
            id: cut
            preview: page.parts.cut_preview
            visible: page.parts.cut_preview.source !== ""
            Layout.fillWidth: true
            Layout.preferredHeight: width * 9 / 16 * 0.6
        }
        Connections {
            target: page
            function onPreviewReady() { cut.togglePlay() }
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("transitions.render_transition"); iconName: "blend" }
    LogView { Layout.fillWidth: true; log: page.log }
}
