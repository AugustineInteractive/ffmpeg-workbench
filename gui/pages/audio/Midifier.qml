import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// MIDIfier: a song turned into notes, played back on any instrument.
PageView {
    id: root
    subtitle: qsTr("midifier.subtitle")
    readonly property var deps: page ? page.parts.deps : null
    readonly property var o: page ? page.parts.options.vars : null

    Section {
        iconName: "list-checks"
        title: qsTr("midifier.section.deps")
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s3
            Label {
                text: root.deps ? root.deps.text : ""
                font.family: Ui.mono
                font.pixelSize: Ui.textSmall
                color: root.deps && root.deps.tone === "ok" ? Skin.c.ok
                     : root.deps && root.deps.tone === "bad" ? Skin.c.warn : Skin.c.textDim
                Layout.fillWidth: true
            }
            Button {
                text: qsTr("midifier.choose_soundfont")
                iconName: "file-music"
                onClicked: page.chooseSoundfont()
                B.ToolTip.text: qsTr("midifier.use_any_general_midi_soundfont_sf2_sf3")
                Layout.alignment: Qt.AlignTop
            }
        }
    }

    Section {
        iconName: "files"
        title: qsTr("midifier.section.source")
        FileRow { box: page.parts.src_row; label: qsTr("midifier.input_file") }
    }

    Section {
        iconName: "workflow"
        title: qsTr("midifier.section.pipeline")
        GridLayout {
            Layout.fillWidth: true
            columns: root.width > 900 ? 3 : 1
            columnSpacing: Ui.s3
            rowSpacing: Ui.s3
            Repeater {
                model: page.steps
                delegate: RowLayout {
                    required property var modelData
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    Layout.alignment: Qt.AlignTop
                    spacing: Ui.s3
                    Rectangle {
                        width: 28; height: 28; radius: 14
                        color: Skin.c.accent
                        Layout.alignment: Qt.AlignTop
                        Text { anchors.centerIn: parent; text: modelData.num; color: Skin.c.textOnAccent; font.weight: Font.Bold; font.pixelSize: Ui.text }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        Label { text: modelData.title; font.weight: Font.DemiBold; Layout.fillWidth: true }
                        Hint { text: modelData.desc; Layout.fillWidth: true }
                    }
                }
            }
        }
    }

    Section {
        iconName: "piano"
        title: qsTr("midifier.section.options")
        FormRow {
            label: qsTr("midifier.midi_program")
            labelWidth: 200
            Choice { variable: root.o ? root.o.program : null; model: page.parts.options.programs; implicitWidth: 300 }
        }
        FormRow {
            label: qsTr("midifier.gain_label")
            labelWidth: 200
            Field { variable: root.o ? root.o.gain : null; mono: true; implicitWidth: 80 }
            Hint { text: qsTr("midifier.gain_hint"); Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("midifier.sample_rate")
            labelWidth: 200
            Choice { variable: root.o ? root.o.rate : null; model: ["22050", "44100", "48000"]; implicitWidth: 120 }
            Hint { text: "Hz" }
        }
        FormRow {
            label: qsTr("midifier.note_thresh")
            labelWidth: 200
            Field { variable: root.o ? root.o.noteThresh : null; mono: true; implicitWidth: 80 }
            Hint { text: qsTr("midifier.note_thresh_hint"); Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("midifier.min_note")
            labelWidth: 200
            Field { variable: root.o ? root.o.minNote : null; mono: true; implicitWidth: 80 }
            Hint { text: qsTr("midifier.min_note_hint"); Layout.fillWidth: true }
        }
        Check { text: qsTr("midifier.save_midi"); variable: root.o ? root.o.saveMidi : null }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Check { text: qsTr("midifier.melody"); variable: root.o ? root.o.melody : null }
            Hint { text: qsTr("midifier.melody_hint"); Layout.fillWidth: true }
        }
    }

    Section {
        iconName: "file-output"
        title: qsTr("midifier.section.output")
        OutputRow { box: page.parts.out_row; label: qsTr("midifier.save_as") }
    }
    RenderButton { page: root.page; text: qsTr("midifier.run_btn"); iconName: "piano" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 10 }
}
