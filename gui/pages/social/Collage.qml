import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// Video Collage: up to 100 clips on one screen, laid out on a picture of it.
PageView {
    id: root
    subtitle: qsTr("collage.any_number_of_clips_on_one_screen")
    readonly property var clips: page.parts.clips
    readonly property var layoutBox: page.parts.layout
    readonly property bool customLength: { page.vars._length_var.value; return page.custom_length() }

    Section {
        iconName: "layout-dashboard"
        title: qsTr("collage.grid_layout_section")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s3
            Choice { variable: root.layoutBox.choice; model: root.layoutBox.choices; implicitWidth: 340 }
            Radio { text: qsTr("collage.show_whole_clips_bars_where_shapes_differ"); variable: root.layoutBox.fit; value: "fit"; height: Ui.control }
            Radio { text: qsTr("collage.fill_each_space_crop_the_edges"); variable: root.layoutBox.fit; value: "fill"; height: Ui.control }
        }
        CollageBoard {
            page: root.page
            fillMode: root.layoutBox.fit.value
            Layout.preferredHeight: 380
        }
        Label { text: page.layoutWords; color: Skin.c.accent; Layout.fillWidth: true }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { iconName: "plus"; text: qsTr("collage.add_videos_button"); onClicked: root.clips.add_dialog() }
            Button { iconName: "trash-2"; text: qsTr("collage.remove_button"); enabled: root.clips.rows.length > 0; onClicked: root.clips.remove_selected() }
            Button { iconName: "arrow-up"; enabled: root.clips.rows.length > 1; onClicked: root.clips.move(-1); B.ToolTip.text: qsTr("chapter_markers.move_up_button") }
            Button { iconName: "arrow-down"; enabled: root.clips.rows.length > 1; onClicked: root.clips.move(1); B.ToolTip.text: qsTr("chapter_markers.move_down_button") }
            Button { kind: "ghost"; iconName: "eraser"; text: qsTr("collage.clear_button"); onClicked: root.clips.clear() }
            Label { text: root.clips.countText; dim: true; height: Ui.control }
        }
        // the chosen clip's own name, drawn on the collage
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            visible: root.clips.chosen >= 0
            Label { text: qsTr("collage.clip_name") }
            Field {
                id: nameField
                Layout.fillWidth: true
                text: root.clips.chosen >= 0 && root.clips.chosen < root.clips.rows.length ? root.clips.rows[root.clips.chosen].label : ""
                placeholderText: qsTr("collage.name_shown_on_the_collage")
                onEditingFinished: root.clips.rename(root.clips.chosen, text)
            }
        }
        // every clip, in order (click to choose, Ctrl-click for several)
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(6, Math.max(1, root.clips.rows.length)) * 30 + 4
            visible: root.clips.rows.length > 0
            radius: Ui.radiusSmall
            color: Skin.c.field
            border.color: Skin.c.line
            ListView {
                id: list
                anchors.fill: parent
                anchors.margins: 2
                clip: true
                model: root.clips.rows
                B.ScrollBar.vertical: B.ScrollBar {}
                delegate: Rectangle {
                    required property var modelData
                    width: ListView.view.width
                    height: 30
                    radius: 4
                    color: modelData.chosen ? Skin.c.accentSoft : (rowHover.hovered ? Skin.c.cardHover : "transparent")
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: Ui.s2
                        anchors.rightMargin: Ui.s2
                        spacing: Ui.s2
                        Text { text: "#" + (modelData.index + 1); color: Skin.c.textDim; font.family: Ui.mono; font.pixelSize: Ui.textSmall; Layout.preferredWidth: 40 }
                        Image { source: modelData.thumb; Layout.preferredWidth: 40; Layout.preferredHeight: 23; fillMode: Image.PreserveAspectCrop; asynchronous: true }
                        Text { text: modelData.name; color: Skin.c.text; font.pixelSize: Ui.textSmall; elide: Text.ElideMiddle; Layout.fillWidth: true }
                        Text { text: modelData.time; color: Skin.c.textDim; font.family: Ui.mono; font.pixelSize: Ui.textSmall }
                    }
                    HoverHandler { id: rowHover }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: function(m) { root.clips.select(modelData.index, (m.modifiers & Qt.ControlModifier) !== 0) }
                    }
                }
                Keys.onDeletePressed: root.clips.remove_selected()
            }
        }
    }

    Section {
        iconName: "settings-2"
        title: qsTr("collage.output_settings_section")
        FormRow {
            label: qsTr("collage.output_resolution_label")
            Field { variable: page.vars._out_w; implicitWidth: 76; mono: true }
            Label { text: "×" }
            Field { variable: page.vars._out_h; implicitWidth: 76; mono: true }
            Repeater {
                model: page.lists.sizes
                delegate: Button {
                    required property var modelData
                    small: true
                    text: modelData.text
                    kind: String(page.vars._out_w.value) === String(modelData.w) && String(page.vars._out_h.value) === String(modelData.h) ? "primary" : "normal"
                    onClicked: page.set_out_size(modelData.w, modelData.h)
                }
            }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("collage.grid_padding_label")
            Field { variable: page.vars._pad_var; implicitWidth: 60; mono: true }
            Label { text: qsTr("collage.px_background") }
            Choice { variable: page.vars._bg_colour; model: page.lists.backgrounds; implicitWidth: 140 }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("collage.sound")
            Choice { variable: page.vars._audio_mode; model: page.lists.audio }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("collage.length")
            Choice { variable: page.vars._length_var; model: page.lists.lengths }
            Field { variable: page.vars._custom_len; implicitWidth: 80; mono: true; enabled: root.customLength }
            Item { Layout.fillWidth: true }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Check { text: qsTr("collage.loop_shorter_clips"); variable: page.vars._loop_var }
            Row {
                spacing: Ui.s2
                enabled: !page.vars._loop_var.value
                opacity: enabled ? 1 : 0.5
                Label { text: qsTr("collage.otherwise_when_a_clip_ends"); anchors.verticalCenter: parent.verticalCenter }
                Choice { variable: page.vars._end_var; model: page.lists.ends }
            }
        }
        Check {
            text: qsTr("collage.clip_names")
            variable: page.parts.names.tick
            B.ToolTip.text: qsTr("collage.clip_names_tip")
            B.ToolTip.visible: hovered
            B.ToolTip.delay: 600
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_box }
    RenderButton { page: root.page; text: qsTr("collage.build_collage"); iconName: "layout-dashboard" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 4 }
}
