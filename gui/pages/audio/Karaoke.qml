import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Karaoke Generator: lyrics found, the singer taken out, the words lit as sung.
PageView {
    id: root
    subtitle: qsTr("karaoke.subtitle")
    readonly property var note: page ? page.parts.whisper_note : null
    headerExtra: [
        Button { text: qsTr("common.surprise_me"); iconName: "dices"; onClicked: page.surprise() }
    ]

    // the speech engine: ready, or its model still to download
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: bannerRow.implicitHeight + Ui.s3 * 2
        radius: Ui.radius
        color: Skin.c.card
        border.color: root.note && root.note.tone === "ok" ? Skin.c.ok
                    : root.note && root.note.tone === "bad" ? Skin.c.bad : Skin.c.line
        RowLayout {
            id: bannerRow
            anchors.fill: parent
            anchors.margins: Ui.s3
            spacing: Ui.s3
            Icon {
                name: root.note && root.note.tone === "ok" ? "circle-check"
                    : root.note && root.note.tone === "bad" ? "triangle-alert" : "info"
                size: 18
                color: root.note && root.note.tone === "ok" ? Skin.c.ok
                     : root.note && root.note.tone === "bad" ? Skin.c.bad : Skin.c.textDim
            }
            Label { text: root.note ? root.note.text : ""; Layout.fillWidth: true }
            Button {
                text: qsTr("karaoke.install_whisper_button")
                iconName: "download"
                enabled: root.note ? !root.note.busy : true
                onClicked: page.installWhisper()
            }
        }
    }

    Section {
        iconName: "files"
        title: qsTr("common.files")
        FileRow { box: page.parts.src_row; label: qsTr("karaoke.music_video_label") }
    }

    Section {
        iconName: "mic-vocal"
        title: qsTr("karaoke.karaoke_settings_section")
        FormRow {
            label: qsTr("karaoke.whisper_model_label")
            labelWidth: 150
            Choice { variable: page.vars._model_var; model: page.modelChoices; Layout.fillWidth: true }
            Label { text: qsTr("karaoke.language") }
            Choice { variable: page.vars._lang_var; model: page.langChoices; implicitWidth: 160 }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s3
            Slider {
                Layout.fillWidth: true
                Layout.maximumWidth: 440
                label: qsTr("karaoke.video_darkness_label")
                variable: page.vars._darkness; from: 0.05; to: 0.65; step: 0.01
            }
            Hint { text: qsTr("karaoke.max_brightness_hint"); Layout.fillWidth: true }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s4
            RowLayout {
                spacing: Ui.s2
                Label { text: qsTr("karaoke.subtitle_font_label") }
                Field { variable: page.vars._font_size; mono: true; implicitWidth: 64 }
                Label { text: qsTr("karaoke.px_label"); dim: true }
            }
            RowLayout {
                spacing: Ui.s2
                Label { text: qsTr("karaoke.unsung_colour_label") }
                Rectangle { width: 18; height: 18; radius: 9; color: page.swatch(page.vars._col_unsung.value); border.color: Skin.c.lineStrong }
                Choice { variable: page.vars._col_unsung; model: page.colourChoices; implicitWidth: 130 }
            }
            RowLayout {
                spacing: Ui.s2
                Label { text: qsTr("karaoke.fill_colour_label") }
                Rectangle { width: 18; height: 18; radius: 9; color: page.swatch(page.vars._col_sung.value); border.color: Skin.c.lineStrong }
                Choice { variable: page.vars._col_sung; model: page.colourChoices; implicitWidth: 130 }
            }
        }
        Check { text: qsTr("karaoke.remove_vocals_checkbox"); variable: page.vars._rm_vocals; Layout.fillWidth: true }
        Check { text: qsTr("karaoke.two_lines"); variable: page.vars._two_lines; Layout.fillWidth: true }
    }

    Section {
        iconName: "file-output"
        title: qsTr("section.output")
        OutputRow { box: page.parts.out_row }
    }
    RenderButton { page: root.page; text: qsTr("karaoke.generate_button"); iconName: "mic-vocal" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 8 }
}
