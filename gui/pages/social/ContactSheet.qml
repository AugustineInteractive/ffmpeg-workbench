import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// Contact Sheet: a grid of frames from a video, the real sheet shown small.
PageView {
    id: root
    subtitle: qsTr("contact_sheet.a_grid_of_frames_from_a_video")

    component Number: FormRow {
        id: num
        property var variable: null
        property string unit: ""
        labelWidth: 110
        Field { variable: num.variable; implicitWidth: 76; mono: true }
        Hint { text: num.unit; visible: text !== ""; Layout.fillWidth: true }
    }

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 420
            radius: Ui.radius
            color: Skin.c.field
            border.color: Skin.c.line
            clip: true
            Image {
                anchors.fill: parent
                anchors.margins: Ui.s2
                source: page.sheet
                fillMode: Image.PreserveAspectFit
                asynchronous: true
                cache: false
                smooth: true
                mipmap: true
            }
            Column {
                anchors.centerIn: parent
                visible: page.sheet === ""
                spacing: Ui.s2
                Icon { anchors.horizontalCenter: parent.horizontalCenter; name: "layout-grid"; size: 36; color: Skin.c.textDim }
                Hint { text: page.status; anchors.horizontalCenter: parent.horizontalCenter }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button {
                iconName: "chevron-left"
                text: qsTr("contact_sheet.previous_set").replace("◀", "").trim()
                enabled: page.setNumber > 1
                onClicked: page.step(-1)
                B.ToolTip.text: qsTr("contact_sheet.back_to_the_set_before")
            }
            Label {
                text: Ui.fmt(qsTr("contact_sheet.set_variant"), {variant: page.setNumber})
                color: Skin.c.accent
                font.weight: Font.Bold
                horizontalAlignment: Text.AlignHCenter
                Layout.preferredWidth: 80
            }
            Button {
                iconName: "chevron-right"
                text: qsTr("contact_sheet.next_set").replace("▶", "").trim()
                onClicked: page.step(1)
                B.ToolTip.text: qsTr("contact_sheet.other_moments_from_the_video_the_sets")
            }
            Button { kind: "ghost"; iconName: "rotate-ccw"; text: qsTr("contact_sheet.first_set").replace("⟲", "").trim(); onClicked: page.first_set() }
            Label {
                text: page.status
                color: page.statusBad ? Skin.c.bad : Skin.c.textDim
                font.pixelSize: Ui.textSmall
                horizontalAlignment: Text.AlignRight
                Layout.fillWidth: true
            }
        }
    }

    GridLayout {
        id: cols
        Layout.fillWidth: true
        columns: width > 900 ? 3 : (width > 600 ? 2 : 1)
        columnSpacing: Ui.s4
        rowSpacing: Ui.s4

        Section {
            iconName: "grid-3x3"
            title: qsTr("contact_sheet.grid")
            Layout.alignment: Qt.AlignTop
            Flow {
                Layout.fillWidth: true
                spacing: Ui.s1
                Repeater {
                    model: page.grids
                    delegate: Button {
                        required property var modelData
                        small: true
                        text: modelData.cols + "×" + modelData.rows
                        kind: String(page.vars.cols_var.value) === String(modelData.cols)
                              && String(page.vars.rows_var.value) === String(modelData.rows) ? "primary" : "normal"
                        onClicked: page.grid(modelData.cols, modelData.rows)
                    }
                }
            }
            Number { label: qsTr("frame_extractor.columns_label"); variable: page.vars.cols_var }
            Number { label: qsTr("frame_extractor.rows_label"); variable: page.vars.rows_var }
            Number { label: qsTr("contact_sheet.tile_width"); variable: page.vars.tile_var; unit: "px" }
            Number { label: qsTr("contact_sheet.gap"); variable: page.vars.gap_var; unit: "px" }
            Number { label: qsTr("hard_subber.margin"); variable: page.vars.margin_var; unit: "px" }
            Number { label: qsTr("contact_sheet.border_2"); variable: page.vars.border_var; unit: "px" }
            Flow {
                Layout.fillWidth: true
                spacing: Ui.s2
                Row { spacing: Ui.s2; Label { text: qsTr("intro_maker.background_section"); anchors.verticalCenter: parent.verticalCenter } ColourButton { colour: page.parts.bg_btn } }
                Row { spacing: Ui.s2; Label { text: qsTr("contact_sheet.border"); anchors.verticalCenter: parent.verticalCenter } ColourButton { colour: page.parts.border_btn } }
            }
        }

        Section {
            iconName: "film"
            title: qsTr("contact_sheet.frames")
            Layout.alignment: Qt.AlignTop
            Label { text: qsTr("contact_sheet.take_frames") }
            Choice { variable: page.parts.sampling.text; model: page.parts.sampling.labels; Layout.fillWidth: true }
            Label { text: qsTr("contact_sheet.shot_changes"); enabled: page.scenes; opacity: enabled ? 1 : 0.5 }
            Choice {
                variable: page.parts.sensitivity.text; model: page.parts.sensitivity.labels
                Layout.fillWidth: true
                enabled: page.scenes
            }
            Number { label: qsTr("contact_sheet.skip_start"); variable: page.vars.skip_start_var; unit: "%" }
            Number { label: qsTr("contact_sheet.skip_end"); variable: page.vars.skip_end_var; unit: "%" }
            Check {
                text: qsTr("contact_sheet.skip_dark_frames"); variable: page.vars.skip_dark_var
                B.ToolTip.text: qsTr("contact_sheet.skip_dark_frames_tip")
                B.ToolTip.visible: hovered
                B.ToolTip.delay: 600
            }
            Hint { text: qsTr("contact_sheet.skipping_leaves_out_opening_titles_and_end"); Layout.fillWidth: true }
        }

        Section {
            iconName: "type"
            title: qsTr("watermark.text")
            Layout.alignment: Qt.AlignTop
            GridLayout {
                Layout.fillWidth: true
                columns: 2
                columnSpacing: Ui.s2
                rowSpacing: 0
                Repeater {
                    model: page.parts.text.details
                    delegate: Check {
                        required property var modelData
                        text: modelData.text
                        variable: modelData.var
                        Layout.fillWidth: true
                    }
                }
            }
            FormRow {
                label: qsTr("chapter_markers.title")
                labelWidth: 110
                Field {
                    variable: page.parts.text.vars.title
                    Layout.fillWidth: true
                    placeholderText: qsTr("contact_sheet.shown_in_place_of_the_file_name")
                }
            }
            FormRow {
                label: qsTr("contact_sheet.times")
                labelWidth: 110
                Choice { variable: page.parts.text.cornerBox.text; model: page.parts.text.cornerBox.labels; Layout.fillWidth: true }
            }
            Check { text: qsTr("contact_sheet.tile_numbers"); variable: page.parts.text.vars.numbers }
            FormRow {
                label: qsTr("hard_subber.font_label")
                labelWidth: 110
                Choice { variable: page.parts.text.vars.font; model: page.parts.text.fonts; Layout.fillWidth: true }
            }
            Number { label: qsTr("titles.text_size"); variable: page.parts.text.vars.size; unit: "(0 = automatic)" }
            Row { spacing: Ui.s2; Label { text: qsTr("intro_maker.text_colour"); anchors.verticalCenter: parent.verticalCenter } ColourButton { colour: page.parts.text.colour } }
        }
    }

    OutputSection {
        box: page.parts.out_row
        FormRow {
            label: qsTr("contact_sheet.picture")
            labelWidth: 150
            Choice { variable: page.parts.picture.text; model: page.parts.picture.labels }
            Label { text: qsTr("common.quality"); Layout.leftMargin: Ui.s4 }
            Field { variable: page.vars.quality_var; implicitWidth: 70; mono: true }
            Item { Layout.fillWidth: true }
        }
    }
    RenderButton { page: root.page; text: qsTr("contact_sheet.save_contact_sheet"); iconName: "save" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 4 }
}
