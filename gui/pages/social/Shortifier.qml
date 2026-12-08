import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// The Shortifier: any video in the shape a platform wants.
PageView {
    id: root
    subtitle: qsTr("shortifier.reformat_any_video_for_shorts_tiktok_reels")
    readonly property bool custom: page.vars.platform_var.value === page.platformChoices[page.platformChoices.length - 1]
    readonly property bool cropping: page.vars.bg_var.value === page.backgroundChoices[0]

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        CompareView { compare: page.parts.compare; afterLabel: qsTr("shortifier.result"); viewHeight: 320; split: false }
    }

    Section {
        iconName: "smartphone"
        title: qsTr("shortifier.format")
        FormRow {
            label: qsTr("shortifier.platform")
            labelWidth: 140
            Choice { variable: page.vars.platform_var; model: page.platformChoices; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("shortifier.custom")
            labelWidth: 140
            visible: root.custom
            Field { variable: page.vars.cw_var; implicitWidth: 80; mono: true }
            Label { text: "×" }
            Field { variable: page.vars.ch_var; implicitWidth: 80; mono: true }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("side_by_side.layout_label")
            labelWidth: 140
            Choice { variable: page.vars.bg_var; model: page.backgroundChoices; Layout.fillWidth: true }
            ColourButton { colour: page.parts.colour_btn }
        }
        FormRow {
            label: qsTr("shortifier.keep")
            labelWidth: 140
            enabled: root.cropping
            opacity: enabled ? 1 : 0.5
            Choice { variable: page.vars.anchor_var; model: page.anchorChoices }
            Hint { text: qsTr("shortifier.which_part_to_keep_when_cropping"); Layout.fillWidth: true }
        }
    }

    Section {
        iconName: "timer"
        title: qsTr("collage.length")
        FormRow {
            label: qsTr("collage.length")
            labelWidth: 140
            Choice { variable: page.vars.too_long_var; model: page.tooLongChoices }
            Hint { text: qsTr("shortifier.when_too_long"); Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("shortifier.start_at")
            labelWidth: 140
            MomentField { moment: page.parts.start }
            Hint { text: qsTr("shortifier.start_at_hint"); Layout.fillWidth: true }
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("shortifier.shortify"); iconName: "smartphone" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
