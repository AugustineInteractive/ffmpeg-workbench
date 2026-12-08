import QtQuick
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Quick adjustments: the All-in-One Builder's own step - the everyday changes,
// each switched on when wanted.
PageView {
    id: root
    title: qsTr("builder.quick")
    subtitle: qsTr("builder.quick_sub")
    iconName: "sliders-horizontal"
    readonly property var s: page.parts

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        Hint { text: page.length; visible: text !== "" }
    }

    QuickSection {
        section: s._sec_trim; title: qsTr("all_in_one.trim"); iconName: "scissors"
        FormRow { label: qsTr("frame_extractor.from"); SpanFields { span: s._sec_trim.span_part } }
    }

    QuickSection {
        section: s._sec_scale; title: qsTr("all_in_one.scale_resolution"); iconName: "scaling"
        FormRow {
            label: qsTr("common.preset")
            Choice { variable: s._sec_scale.vars.preset; model: s._sec_scale.presets }
        }
        FormRow {
            label: qsTr("builder.q.size")
            Field { variable: s._sec_scale.vars.width; implicitWidth: 90; mono: true }
            Label { text: "×"; dim: true }
            Field { variable: s._sec_scale.vars.height; implicitWidth: 90; mono: true }
            Hint { text: qsTr("all_in_one.1_auto_aspect") }
        }
        FormRow {
            label: qsTr("loudness.algorithm_label")
            Choice { variable: s._sec_scale.vars.algo; model: s._sec_scale.algos; implicitWidth: 260 }
        }
        Check { text: qsTr("all_in_one.pad_to_exact_size_adds_black_bars"); variable: s._sec_scale.vars.pad }
    }

    QuickSection {
        section: s._sec_fps; title: qsTr("all_in_one.frame_rate"); iconName: "film"
        FormRow {
            label: qsTr("fps.target_fps_label")
            Field { variable: s._sec_fps.vars.fps; implicitWidth: 90; mono: true }
            Hint { text: qsTr("all_in_one.or_type_any_value") }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s1
            Repeater {
                model: ["23.976", "24", "25", "29.97", "30", "48", "50", "59.94", "60", "120"]
                delegate: Button {
                    required property string modelData
                    small: true
                    text: modelData
                    kind: s._sec_fps.vars.fps.value === modelData ? "primary" : "normal"
                    onClicked: s._sec_fps.vars.fps.value = modelData
                }
            }
        }
    }

    QuickSection {
        section: s._sec_rotate; title: qsTr("all_in_one.rotate_flip"); iconName: "rotate-cw"
        FormRow {
            label: qsTr("all_in_one.rotation")
            Radio { text: qsTr("builder.q.rot_none"); value: "0"; variable: s._sec_rotate.vars.rotate }
            Radio { text: qsTr("builder.q.rot_cw"); value: "90"; variable: s._sec_rotate.vars.rotate }
            Radio { text: qsTr("builder.q.rot_180"); value: "180"; variable: s._sec_rotate.vars.rotate }
            Radio { text: qsTr("builder.q.rot_ccw"); value: "270"; variable: s._sec_rotate.vars.rotate }
        }
        RowLayout {
            spacing: Ui.s5
            Check { text: qsTr("all_in_one.flip_horizontal_mirror"); variable: s._sec_rotate.vars.flip_h }
            Check { text: qsTr("all_in_one.flip_vertical"); variable: s._sec_rotate.vars.flip_v }
        }
    }

    QuickSection {
        section: s._sec_speed; title: qsTr("all_in_one.speed"); iconName: "gauge"
        FormRow {
            label: qsTr("speed_ramp.speed_multiplier_label")
            Field { variable: s._sec_speed.vars.speed; implicitWidth: 90; mono: true }
            Hint { text: qsTr("all_in_one.0_5_half_speed_2_0_double") }
        }
        Check { text: qsTr("all_in_one.preserve_audio_pitch_atempo"); variable: s._sec_speed.vars.keep_pitch }
        Hint { text: qsTr("all_in_one.when_off_audio_speeds_up_slows_down") }
    }

    QuickSection {
        section: s._sec_colour; title: qsTr("all_in_one.color_image"); iconName: "palette"
        GridLayout {
            Layout.fillWidth: true
            columns: 2
            columnSpacing: Ui.s5
            Slider { Layout.fillWidth: true; label: qsTr("builder.q.brightness"); variable: s._sec_colour.vars.brightness; from: -1; to: 1; step: 0.05 }
            Slider { Layout.fillWidth: true; label: qsTr("builder.q.contrast"); variable: s._sec_colour.vars.contrast; from: 0.1; to: 3; step: 0.05 }
            Slider { Layout.fillWidth: true; label: qsTr("builder.q.saturation"); variable: s._sec_colour.vars.saturation; from: 0; to: 3; step: 0.05 }
            Slider { Layout.fillWidth: true; label: qsTr("builder.q.gamma"); variable: s._sec_colour.vars.gamma; from: 0.1; to: 5; step: 0.05 }
            Slider { Layout.fillWidth: true; label: qsTr("builder.q.hue"); variable: s._sec_colour.vars.hue; from: -180; to: 180; step: 5 }
        }
        Button { text: qsTr("all_in_one.reset_all_to_defaults"); iconName: "undo-2"; onClicked: page.resetColour() }
    }

    QuickSection {
        section: s._sec_denoise; title: qsTr("all_in_one.denoise"); iconName: "sparkles"
        FormRow {
            label: qsTr("loudness.algorithm_label")
            Radio { text: qsTr("builder.q.hqdn3d"); value: "hqdn3d"; variable: s._sec_denoise.vars.algo }
            Radio { text: qsTr("builder.q.nlmeans"); value: "nlmeans"; variable: s._sec_denoise.vars.algo }
        }
        FormRow {
            label: qsTr("sharpen.strength_label")
            Choice { variable: s._sec_denoise.vars.strength; model: [{ value: "Light", text: qsTr("builder.q.light") }, { value: "Medium", text: qsTr("builder.q.medium") }, { value: "Strong", text: qsTr("builder.q.strong") }, { value: "Aggressive", text: qsTr("builder.q.aggressive") }] }
        }
    }

    QuickSection {
        section: s._sec_sharpen; title: qsTr("all_in_one.sharpen"); iconName: "focus"
        FormRow {
            label: qsTr("all_in_one.kernel_size_odd")
            Choice { variable: s._sec_sharpen.vars.size; model: ["3", "5", "7"]; implicitWidth: 90 }
        }
        FormRow {
            label: qsTr("all_in_one.amount_luma")
            Field { variable: s._sec_sharpen.vars.amount; implicitWidth: 90; mono: true }
            Hint { text: qsTr("all_in_one.0_5_subtle_1_0_standard_2") }
        }
    }

    QuickSection {
        section: s._sec_audio; title: qsTr("all_in_one.audio_processing"); iconName: "volume-2"
        RowLayout {
            spacing: Ui.s2
            Check { text: qsTr("all_in_one.adjust_volume"); variable: s._sec_audio.vars.volume_on }
            Field { variable: s._sec_audio.vars.volume; implicitWidth: 80; mono: true; enabled: !!s._sec_audio.vars.volume_on.value }
            Hint { text: qsTr("all_in_one.1_0_no_change_2_0_double") }
        }
        RowLayout {
            spacing: Ui.s2
            Check { text: qsTr("all_in_one.loudness_normalise_to"); variable: s._sec_audio.vars.loudness_on }
            Field { variable: s._sec_audio.vars.loudness_target; implicitWidth: 80; mono: true; enabled: !!s._sec_audio.vars.loudness_on.value }
            Hint { text: qsTr("all_in_one.lufs_youtube_14_broadcast_23") }
        }
    }

    QuickSection {
        section: s._sec_text; title: qsTr("all_in_one.text_watermark_overlay"); iconName: "type"
        FormRow {
            label: qsTr("intro_maker.text_label")
            Field { variable: s._sec_text.vars.text; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("slideshow.size")
            Field { variable: s._sec_text.vars.size; implicitWidth: 80; mono: true }
            Label { text: qsTr("all_in_one.colour") }
            Choice { variable: s._sec_text.vars.colour; model: [{ value: "white", text: qsTr("builder.q.white") }, { value: "yellow", text: qsTr("builder.q.yellow") }, { value: "red", text: qsTr("builder.q.red") }, { value: "cyan", text: qsTr("builder.q.cyan") }, { value: "black", text: qsTr("builder.q.black") }, { value: "orange", text: qsTr("builder.q.orange") }] }
        }
        FormRow {
            label: qsTr("side_by_side.label_position_label")
            Choice { variable: s._sec_text.vars.place; model: s._sec_text.places }
        }
        FormRow { label: qsTr("all_in_one.show_from"); SpanFields { span: s._sec_text.span_part } }
    }

    QuickSection {
        section: s._sec_fade; title: qsTr("all_in_one.fade_in_fade_out"); iconName: "sunrise"
        RowLayout {
            spacing: Ui.s2
            Check { text: qsTr("all_in_one.fade_in_duration_s"); variable: s._sec_fade.vars.fade_in_on }
            Field { variable: s._sec_fade.vars.fade_in; implicitWidth: 80; mono: true; enabled: !!s._sec_fade.vars.fade_in_on.value }
        }
        RowLayout {
            spacing: Ui.s2
            Check { text: qsTr("all_in_one.fade_out_duration_s"); variable: s._sec_fade.vars.fade_out_on }
            Field { variable: s._sec_fade.vars.fade_out; implicitWidth: 80; mono: true; enabled: !!s._sec_fade.vars.fade_out_on.value }
            Hint { text: qsTr("all_in_one.requires_source_duration_to_be_loaded") }
        }
        Check { text: qsTr("all_in_one.also_fade_audio_in_out"); variable: s._sec_fade.vars.with_sound }
    }

    RenderButton { page: root.page; text: qsTr("all_in_one.render"); iconName: "play" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 4 }
}
