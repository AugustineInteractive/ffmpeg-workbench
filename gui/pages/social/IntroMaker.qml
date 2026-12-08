import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// Intro/Outro Maker: a title card, alone or put before / after a video.
PageView {
    id: root
    subtitle: qsTr("intro_maker.title_cards_with_animated_text_on_their")
    headerExtra: [
        Button { iconName: "dices"; text: qsTr("common.surprise_me"); onClicked: page.surprise() }
    ]
    readonly property var card: page.parts.card
    readonly property var cv: card ? card.cardVars : ({})
    readonly property var cp: card ? card.cardParts : ({})
    readonly property var ch: card ? card.choices : ({})
    readonly property string bg: card ? card.bgKind : ""

    Section {
        iconName: "clapperboard"
        title: qsTr("intro_maker.card")
        Preview {
            preview: page.parts.preview
            controls: false
            Layout.fillWidth: true
            Layout.preferredHeight: Math.round(width * 9 / 16)
            Layout.maximumHeight: 340
        }
        GridLayout {
            Layout.fillWidth: true
            columns: 2
            columnSpacing: Ui.s3
            rowSpacing: Ui.s2
            Label { text: qsTr("chapter_markers.title") }
            Field { variable: root.cv.title_var; Layout.fillWidth: true }
            Label { text: qsTr("slideshow.subtitle_2") }
            Field { variable: root.cv.sub_var; Layout.fillWidth: true }
            Label { text: qsTr("hard_subber.font_label") }
            Flow {
                Layout.fillWidth: true
                spacing: Ui.s2
                Choice { variable: root.cv.font_var; model: root.ch.fonts }
                Choice { variable: root.cv.size_var; model: root.ch.sizes }
            }
            Label { text: qsTr("intro_maker.animation") }
            Flow {
                Layout.fillWidth: true
                spacing: Ui.s2
                Choice { variable: root.cv.anim_var; model: root.ch.animations }
                Choice { variable: root.cv.pos_var; model: root.ch.positions }
            }
            Label { text: qsTr("intro_maker.colours") }
            Flow {
                Layout.fillWidth: true
                spacing: Ui.s2
                Label { text: qsTr("intro_maker.text_colour"); height: Ui.control; dim: true }
                ColourButton { colour: root.cp.text_btn }
                Item { width: Ui.s3; height: 1 }
                Label { text: qsTr("intro_maker.subtitle_outline"); height: Ui.control; dim: true }
                ColourButton { colour: root.cp.accent_btn }
            }
        }
    }

    Section {
        iconName: "image"
        title: qsTr("intro_maker.background_section")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Choice { variable: root.cv.bg_var; model: root.ch.backgrounds }
            Choice {
                variable: root.cv.grad_var; model: root.ch.gradients
                enabled: root.bg === "gradient"
            }
            Label { text: qsTr("intro_maker.colour_1"); height: Ui.control; dim: true; visible: root.bg === "gradient" || root.bg === "solid" }
            ColourButton { colour: root.cp.c1_btn; visible: root.bg === "gradient" || root.bg === "solid" }
            Label { text: qsTr("intro_maker.colour_2"); height: Ui.control; dim: true; visible: root.bg === "gradient" }
            ColourButton { colour: root.cp.c2_btn; visible: root.bg === "gradient" }
        }
        FileRow {
            box: root.cp.bg_row
            label: qsTr("intro_maker.background_file_label")
            visible: root.bg === "file"
        }
    }

    Section {
        iconName: "sliders-horizontal"
        title: qsTr("replacer.options")
        GridLayout {
            Layout.fillWidth: true
            columns: 2
            columnSpacing: Ui.s3
            rowSpacing: Ui.s2
            Label { text: qsTr("gif_maker.length_s") }
            Flow {
                Layout.fillWidth: true
                spacing: Ui.s2
                Field { variable: root.cv.dur_var; implicitWidth: 80; mono: true }
                Choice { variable: root.cv.fps_var; model: root.ch.rates; implicitWidth: 90 }
                Label { text: "fps"; height: Ui.control; dim: true }
            }
            Label { text: qsTr("hard_subber.size_label") }
            Choice { variable: root.cv.res_var; model: root.ch.resolutions }
        }
        Check { text: qsTr("intro_maker.fade_from_to_black"); variable: root.cv.fade_var }
        FileRow { box: root.cp.music_row; label: qsTr("intro_maker.music_optional") }
        FileRow { box: root.cp.logo_row; label: qsTr("intro_maker.logo_optional") }
        FormRow {
            label: qsTr("intro_maker.logo_place")
            labelWidth: 150
            Choice {
                variable: root.cv.logo_place_var; model: root.ch.logoPlaces
                B.ToolTip.text: qsTr("intro_maker.logo_place_tip")
                B.ToolTip.visible: hovered
                B.ToolTip.delay: 600
            }
        }
    }

    Section {
        iconName: "link"
        title: qsTr("intro_maker.attach_to_a_video_optional")
        Choice { variable: page.vars.attach_var; model: page.attachChoices }
        FileRow {
            box: page.parts.main_row
            label: qsTr("intro_maker.main_video")
            enabled: page.vars.attach_var.value !== page.attachChoices[0]
            opacity: enabled ? 1 : 0.5
        }
        Hint { text: qsTr("intro_maker.when_attaching_the_card_is_made_at"); Layout.fillWidth: true }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("intro_maker.create"); iconName: "clapperboard" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
