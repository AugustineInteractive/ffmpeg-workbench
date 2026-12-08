import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Preset Manager: FFmpeg recipes saved, organised, shared and run on a file.
PageView {
    id: root
    subtitle: qsTr("presets.subtitle")
    readonly property var quick: page.parts.quick

    Section {
        iconName: "bookmark"
        title: qsTr("presets.list_section")
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Icon { name: "search"; size: 16; color: Skin.c.textDim }
            Field { variable: page.vars.search_var; Layout.fillWidth: true; placeholderText: qsTr("presets.search") }
            Label { text: qsTr("presets.category_label") }
            Choice { variable: page.vars.cat_filter_var; model: page.categories }
        }
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 280
            radius: Ui.radiusSmall
            color: Skin.c.field
            border.color: Skin.c.line
            ListView {
                anchors.fill: parent
                anchors.margins: 4
                clip: true
                model: page.rows
                boundsBehavior: Flickable.StopAtBounds
                B.ScrollBar.vertical: B.ScrollBar {}
                delegate: Rectangle {
                    id: row
                    required property var modelData
                    width: ListView.view.width
                    height: Math.max(44, words.implicitHeight + 12)  // as tall as its words
                    radius: Ui.radiusSmall - 2
                    color: modelData.selected ? Skin.c.accentSoft : (hover.hovered ? Skin.c.cardHover : "transparent")
                    HoverHandler { id: hover }
                    TapHandler {
                        onTapped: page.select(row.modelData.index)
                        onDoubleTapped: { page.select(row.modelData.index); page.quick_run() }
                    }
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: Ui.s3
                        anchors.rightMargin: Ui.s3
                        spacing: Ui.s3
                        Icon { name: row.modelData.builtin ? "lock" : "bookmark"; size: 14; color: Skin.c.textDim }
                        ColumnLayout {
                            id: words
                            Layout.fillWidth: true
                            spacing: 1
                            Text { text: row.modelData.name; color: row.modelData.builtin ? Skin.c.textDim : Skin.c.text; font.pixelSize: Ui.text; wrapMode: Text.Wrap; Layout.fillWidth: true }
                            Text { text: row.modelData.description; visible: text !== ""; color: Skin.c.textDim; font.pixelSize: Ui.textSmall; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        }
                        Text { text: row.modelData.category; color: Skin.c.textDim; font.pixelSize: Ui.textSmall }
                    }
                }
            }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { text: qsTr("presets.quick_run"); iconName: "play"; kind: "primary"; onClicked: page.quick_run() }
            Button { text: qsTr("presets.delete"); iconName: "trash-2"; onClicked: page.delete_selected() }
            Button { text: qsTr("presets.duplicate"); iconName: "copy"; onClicked: page.duplicate() }
            Button { text: qsTr("presets.export"); iconName: "upload"; onClicked: page.export_presets() }
            Button { text: qsTr("presets.import"); iconName: "download"; onClicked: page.import_presets() }
        }
    }

    Section {
        iconName: "pencil"
        title: qsTr("presets.editor_section")
        FormRow {
            label: qsTr("presets.name_label")
            Field { id: nameField; Layout.fillWidth: true; variable: root.editorVar("ed_name_var") }
        }
        FormRow {
            label: qsTr("presets.category_label")
            PickField { Layout.fillWidth: true; variable: root.editorVar("ed_cat_var"); model: page.editCategories; tip: "" }
        }
        FormRow {
            label: qsTr("presets.description")
            Field { Layout.fillWidth: true; variable: root.editorVar("ed_desc_var") }
        }
        Label { text: qsTr("presets.command_label"); font.weight: Font.DemiBold }
        Hint { text: qsTr("presets.use_input_and_output_as_placeholders"); Layout.fillWidth: true }
        TextBox { id: cmdBox; Layout.fillWidth: true; variable: page.vars.cmd_text; lines: 6 }
        Label { text: qsTr("presets.quick_insert_section"); dim: true }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Repeater {
                model: page.snippets
                delegate: Button { required property var modelData; small: true; text: modelData.text; onClicked: cmdBox.insert(" " + modelData.snippet + " ") }
            }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { text: qsTr("presets.save_button"); iconName: "save"; kind: "primary"; onClicked: page.save_preset() }
            Button { text: qsTr("presets.new_button"); iconName: "file-plus"; onClicked: page.new_preset() }
            Button { text: qsTr("presets.clear_button"); iconName: "eraser"; onClicked: page.clear_editor() }
        }
    }

    Section {
        iconName: "play"
        title: qsTr("presets.quick_run_section")
        FileRow { box: root.quick.sourceBox; label: qsTr("webm_maker.input") }
        OutputRow { box: root.quick.outputBox; label: qsTr("encode_queue.output_label") }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s3
            RenderButton { page: root.page; text: qsTr("presets.run_now_button"); iconName: "play"; Layout.fillWidth: false }
            Button {
                Layout.fillWidth: true
                Layout.maximumWidth: implicitWidth
                iconName: page.parts.sample_job.busy ? "square" : "timer"
                text: page.parts.sample_job.busy ? qsTr("btn.cancel") : page.sampleTry
                onClicked: page.parts.sample_job.busy ? page.parts.sample_job.cancel() : root.quick.try_sample()
            }
            Item { Layout.fillWidth: true }
        }
        Notice { text: root.quick.sampleText; tone: "ok"; iconName: "gauge" }
    }
    LogView { Layout.fillWidth: true; log: page.log; lines: 6 }

    function editorVar(key) { return page.editorVars[key] }
}
