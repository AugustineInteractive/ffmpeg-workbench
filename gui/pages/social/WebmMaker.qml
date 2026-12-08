import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// WebM Maker: a WebM to a size or a quality - Simple (a profile) or Advanced.
PageView {
    id: root
    subtitle: qsTr("webm_maker.subtitle")
    readonly property bool advanced: page.mode === "advanced"
    readonly property var simple: page.parts.simple
    readonly property var target: page.parts.target
    readonly property var codec: page.parts.codec
    readonly property var sound: page.parts.sound
    readonly property var res: page.parts.res
    readonly property var extras: page.parts.extras

    Section {
        iconName: "file-video"
        title: qsTr("section.source_file")
        FileRow { box: page.parts.src_row; label: qsTr("webm_maker.input") }
        Label {
            text: page.sourceInfo
            color: page.sourceBad ? Skin.c.bad : (page.parts.src_row.text !== "" ? Skin.c.accent : Skin.c.textDim)
            font.family: Ui.mono
            font.pixelSize: Ui.textSmall
        }
    }

    // Simple | Advanced
    Rectangle {
        Layout.alignment: Qt.AlignHCenter
        implicitWidth: modes.implicitWidth + 8
        implicitHeight: modes.implicitHeight + 8
        radius: Ui.radius
        color: Skin.c.card
        border.color: Skin.c.line
        Row {
            id: modes
            anchors.centerIn: parent
            spacing: 4
            Button { text: qsTr("webm_maker.simple"); iconName: "wand-sparkles"; kind: root.advanced ? "ghost" : "primary"; onClicked: page.set_mode("simple") }
            Button { text: qsTr("webm_maker.advanced"); iconName: "sliders-horizontal"; kind: root.advanced ? "primary" : "ghost"; onClicked: page.set_mode("advanced") }
        }
    }

    // ── Simple ──────────────────────────────────────────────────────────
    Section {
        visible: !root.advanced
        iconName: "package"
        title: qsTr("webm_maker.profile_size_audio_max_duration")
        Repeater {
            model: root.simple.profiles
            delegate: Radio {
                required property var modelData
                text: modelData.text
                value: modelData.value
                variable: root.simple.vars.profile
            }
        }
        Check { text: qsTr("webm_maker.prioritize_audio_quality_music_mode"); variable: root.simple.vars.music }
        Hint { text: qsTr("webm_maker.boosts_audio_bitrate_video_quality_drops").trim(); Layout.fillWidth: true }
    }
    Section {
        visible: !root.advanced
        iconName: "scissors"
        title: qsTr("webm_maker.trim_optional")
        FormRow {
            label: qsTr("muter.from")
            labelWidth: 80
            SpanFields { span: root.simple.trimSpan; Layout.fillWidth: true }
        }
        Label { text: root.simple.estimate; color: Skin.c.accent; font.family: Ui.mono }
    }

    // ── Advanced ────────────────────────────────────────────────────────
    GridLayout {
        visible: root.advanced
        Layout.fillWidth: true
        columns: width > 820 ? 2 : 1
        columnSpacing: Ui.s4
        rowSpacing: Ui.s4

        ColumnLayout {
            Layout.alignment: Qt.AlignTop
            Layout.fillWidth: true
            Layout.preferredWidth: 1
            spacing: Ui.s4
            Section {
                iconName: "target"
                title: qsTr("webm_maker.target_size_section")
                Check { text: qsTr("webm_maker.enable_size_limit_checkbox"); variable: root.target.vars.limit }
                ColumnLayout {
                    visible: root.target.vars.limit.value
                    Layout.fillWidth: true
                    spacing: Ui.s2
                    RowLayout {
                        spacing: Ui.s2
                        Field { variable: root.target.vars.size; implicitWidth: 90; mono: true; font.pixelSize: Ui.textLarge; horizontalAlignment: TextInput.AlignHCenter }
                        Label { text: "MB"; font.pixelSize: Ui.textLarge }
                    }
                    Flow {
                        Layout.fillWidth: true
                        spacing: Ui.s1
                        Repeater {
                            model: root.target.lists.sizes
                            delegate: Button {
                                required property var modelData
                                small: true
                                text: Ui.fmt(qsTr("webm_maker.mb_mb"), {mb: modelData})
                                kind: String(root.target.vars.size.value) === String(modelData) ? "primary" : "normal"
                                onClicked: root.target.vars.size.value = String(modelData)
                            }
                        }
                    }
                    Hint { text: root.target.budget; color: root.target.budgetOk ? Skin.c.accent : Skin.c.bad; Layout.fillWidth: true }
                }
                ColumnLayout {
                    visible: !root.target.vars.limit.value
                    Layout.fillWidth: true
                    spacing: Ui.s2
                    Slider { Layout.fillWidth: true; label: qsTr("webm_maker.crf_section"); variable: root.target.vars.crf; from: 0; to: 63; step: 1 }
                    Hint { text: qsTr("webm_maker.crf_hint"); Layout.fillWidth: true }
                }
            }
            Section {
                iconName: "gauge"
                title: qsTr("webm_maker.speed_section")
                Choice { variable: root.target.vars.quality; model: root.target.lists.qualities; Layout.fillWidth: true }
                Hint { text: qsTr("webm_maker.lower_quality_faster_encode_higher_quality_very"); Layout.fillWidth: true }
            }
            Section {
                iconName: "film"
                title: qsTr("webm_maker.video_codec_section")
                Repeater {
                    model: root.codec.codecs
                    delegate: Radio {
                        required property var modelData
                        text: modelData.text
                        value: modelData.value
                        variable: root.codec.vars.codec
                        Layout.fillWidth: true
                    }
                }
                Check { text: qsTr("webm_maker.two_pass_checkbox"); variable: root.codec.vars.twoPass; Layout.fillWidth: true }
            }
            Section {
                id: soundBox
                iconName: "audio-lines"
                title: qsTr("webm_maker.audio_section")
                readonly property bool silent: { root.sound.vars.codec.value; return root.sound.silent() }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: Ui.s2
                    Choice { variable: root.sound.vars.codec; model: root.sound.lists.codecs; Layout.fillWidth: true }
                    Label { text: qsTr("webm_maker.bitrate") }
                    Choice { variable: root.sound.vars.bitrate; model: root.sound.lists.bitrates; implicitWidth: 100; enabled: !soundBox.silent }
                }
            }
        }

        ColumnLayout {
            Layout.alignment: Qt.AlignTop
            Layout.fillWidth: true
            Layout.preferredWidth: 1
            spacing: Ui.s4
            Section {
                iconName: "scaling"
                title: qsTr("webm_maker.output_resolution_section")
                Check { text: qsTr("webm_maker.use_source_resolution_checkbox"); variable: root.res.vars.useSource; Layout.fillWidth: true }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: Ui.s2
                    enabled: !root.res.vars.useSource.value
                    opacity: enabled ? 1 : 0.5
                    Check { text: qsTr("webm_maker.lock_aspect_ratio"); variable: root.res.vars.lock }
                    RowLayout {
                        Layout.fillWidth: true
                        Label { text: qsTr("crop.width_label"); Layout.preferredWidth: 60 }
                        Track {
                            Layout.fillWidth: true
                            from: 128; to: root.res.tops.w; stepSize: 2
                            value: Number(root.res.vars.w.value)
                            onMoved: root.res.slide_w(Math.round(value))
                        }
                        Field { variable: root.res.vars.wTyped; implicitWidth: 76; mono: true; onEditingFinished: root.res.typed_w() }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Label { text: qsTr("crop.height_label"); Layout.preferredWidth: 60 }
                        Track {
                            Layout.fillWidth: true
                            from: 128; to: root.res.tops.h; stepSize: 2
                            value: Number(root.res.vars.h.value)
                            onMoved: root.res.slide_h(Math.round(value))
                        }
                        Field { variable: root.res.vars.hTyped; implicitWidth: 76; mono: true; onEditingFinished: root.res.typed_h() }
                    }
                    Flow {
                        Layout.fillWidth: true
                        spacing: Ui.s1
                        Repeater {
                            model: root.res.presets
                            delegate: Button {
                                required property var modelData
                                small: true
                                text: modelData.text
                                onClicked: root.res.preset(modelData.w, modelData.h)
                            }
                        }
                    }
                }
            }
            Section {
                iconName: "scissors"
                title: qsTr("webm_maker.trim_section")
                FormRow {
                    label: qsTr("muter.from")
                    labelWidth: 60
                    SpanFields { span: page.parts.trim; Layout.fillWidth: true }
                }
            }
            Section {
                iconName: "settings-2"
                title: qsTr("webm_maker.extra_options_section")
                Flow {
                    Layout.fillWidth: true
                    spacing: Ui.s3
                    Row { spacing: Ui.s2; Label { text: qsTr("webm_maker.fps_label"); anchors.verticalCenter: parent.verticalCenter } Field { variable: root.extras.vars.fps; implicitWidth: 60; mono: true } }
                    Row { spacing: Ui.s2; Label { text: qsTr("webm_maker.pixel_format"); anchors.verticalCenter: parent.verticalCenter } Choice { variable: root.extras.pix.text; model: root.extras.pix.labels } }
                }
                Flow {
                    Layout.fillWidth: true
                    spacing: Ui.s4
                    Check { text: qsTr("webm_maker.strip_metadata_checkbox"); variable: root.extras.vars.stripMeta }
                    Check { text: qsTr("webm_maker.loop_flag_checkbox"); variable: root.extras.vars.loop }
                }
                Flow {
                    Layout.fillWidth: true
                    spacing: Ui.s3
                    visible: root.codec.vars.codec.value === "VP9"
                    Row {
                        spacing: Ui.s2
                        Label { text: qsTr("webm_maker.tile_columns_vp9"); anchors.verticalCenter: parent.verticalCenter }
                        Choice {
                            variable: root.extras.vars.tileCols; model: root.extras.lists.tiles; implicitWidth: 90
                            B.ToolTip.text: qsTr("webm_maker.tile_columns_tooltip")
                            B.ToolTip.visible: hovered
                            B.ToolTip.delay: 600
                        }
                    }
                    Check {
                        text: qsTr("webm_maker.row_mt").trim(); variable: root.extras.vars.rowMt
                        B.ToolTip.text: qsTr("webm_maker.row_mt_tooltip")
                        B.ToolTip.visible: hovered
                        B.ToolTip.delay: 600
                    }
                }
            }
        }
    }

    OutputSection { box: page.parts.out_row; label: qsTr("webm_maker.save_as") }
    RenderButton { page: root.page; text: page.buttonText; iconName: "play" }
    Label { text: page.vars.status_var.value; color: Skin.c.accent; font.weight: Font.DemiBold; Layout.fillWidth: true; elide: Text.ElideMiddle; wrapMode: Text.NoWrap }
    LogView { Layout.fillWidth: true; log: page.log; lines: 8 }
}
