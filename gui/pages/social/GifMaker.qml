import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Pro GIF Maker: a GIF or animated WebP from part of a video.
PageView {
    id: root
    subtitle: qsTr("gif_maker.subtitle")

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        Preview {
            Layout.fillWidth: true
            Layout.preferredHeight: 300
            preview: page.parts.preview
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            B.Slider {
                id: pos
                Layout.fillWidth: true
                from: 0
                to: Math.max(0.01, page.parts.preview.length)
                value: Number(page.vars.pos_var.value)
                enabled: page.parts.preview.length > 0
                onMoved: page.vars.pos_var.value = value
                Keys.onPressed: function(e) {
                    var step = 1 / 30
                    if (e.text === ",") { page.vars.pos_var.value = Math.max(0, value - step); e.accepted = true }
                    else if (e.text === ".") { page.vars.pos_var.value = Math.min(to, value + step); e.accepted = true }
                }
                background: Rectangle {
                    x: pos.leftPadding; y: pos.topPadding + pos.availableHeight / 2 - 2
                    width: pos.availableWidth; height: 4; radius: 2; color: Skin.c.line
                    Rectangle { width: pos.visualPosition * parent.width; height: 4; radius: 2; color: Skin.c.accent }
                }
                handle: Rectangle {
                    x: pos.leftPadding + pos.visualPosition * (pos.availableWidth - width)
                    y: pos.topPadding + pos.availableHeight / 2 - 7
                    width: 14; height: 14; radius: 7; color: Skin.c.text
                }
            }
            Text { text: Tools.clock(Number(page.vars.pos_var.value)); color: Skin.c.textDim; font.family: Ui.mono; font.pixelSize: Ui.textSmall }
            Button { small: true; iconName: "arrow-right-to-line"; text: qsTr("gif_maker.start_here"); onClicked: page.mark_in() }
            Button { small: true; iconName: "arrow-left-to-line"; text: qsTr("gif_maker.end_here"); onClicked: page.mark_out() }
        }
    }

    Section {
        iconName: "film"
        title: "GIF"
        FormRow {
            label: qsTr("splitter.start_label")
            MomentField { moment: page.parts.start }
            Label { text: qsTr("gif_maker.length_s"); Layout.leftMargin: Ui.s4 }
            Field { variable: page.vars.dur_var; implicitWidth: 80; mono: true }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("gif_maker.frame_rate")
            Field { variable: page.vars.fps_var; implicitWidth: 70; mono: true }
            Chips { variable: page.vars.fps_var; model: page.lists.fps }
        }
        FormRow {
            label: qsTr("common.width")
            Field { variable: page.vars.width_var; implicitWidth: 70; mono: true }
            Chips { variable: page.vars.width_var; model: page.lists.width }
        }
        FormRow {
            label: qsTr("intro_maker.colours")
            Choice { variable: page.vars.colours_var; model: page.lists.colours; implicitWidth: 110 }
            Label { text: qsTr("gif_maker.dither_label"); Layout.leftMargin: Ui.s4 }
            Choice { variable: page.vars.dither_var; model: page.ditherChoices; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("gif_maker.loop")
            Choice { variable: page.vars.loop_var; model: page.lists.loops; implicitWidth: 130 }
            Label { text: qsTr("gif_maker.max_size_mb_optional"); Layout.leftMargin: Ui.s4 }
            Field { variable: page.vars.limit_var; implicitWidth: 80; mono: true }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("common.format")
            Choice { variable: page.parts.format.text; model: page.parts.format.labels }
        }
    }

    Section {
        iconName: "sparkles"
        title: qsTr("gif_maker.speed")
        FormRow {
            label: qsTr("gif_maker.speed")
            Choice { variable: page.vars.speed_var; model: page.lists.speeds; implicitWidth: 110 }
            Check { text: qsTr("gif_maker.boomerang"); variable: page.vars.boomerang_var; Layout.leftMargin: Ui.s4 }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("gif_maker.caption")
            Field { variable: page.vars.caption_var; Layout.fillWidth: true }
            Check { text: qsTr("gif_maker.caption_top"); variable: page.vars.caption_top_var }
        }
        FormRow {
            label: qsTr("gif_maker.smooth_loop")
            Check { text: qsTr("gif_maker.smooth_loop_blend"); variable: page.vars.seamless_var; Layout.fillWidth: true }
        }
    }

    OutputSection { box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("gif_maker.create_button"); iconName: "image-play" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
