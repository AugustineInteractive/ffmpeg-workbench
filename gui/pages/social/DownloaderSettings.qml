import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// The Video Downloader's settings: one tab each for the quality, re-encoding,
// sound only, subtitles, SponsorBlock, playlists, the network and signing in.
Section {
    id: root
    property var settings: null
    readonly property var pg: settings ? settings.pages : ({})
    readonly property string mode: settings ? settings.mode : "copy"
    readonly property var tabs: [
        { key: "quality", text: qsTr("youtube.quality"), on: true },
        { key: "encode", text: qsTr("youtube.encode"), on: mode === "encode" },
        { key: "audio", text: qsTr("youtube.audio_only"), on: mode === "audio" },
        { key: "subs", text: qsTr("youtube.subs_meta"), on: true },
        { key: "sponsor", text: qsTr("youtube.sponsorblock"), on: true },
        { key: "playlists", text: qsTr("downloader.playlists"), on: true },
        { key: "network", text: qsTr("youtube.network_advanced"), on: true },
        { key: "login", text: qsTr("youtube.login.tab"), on: true }
    ]

    Flow {
        Layout.fillWidth: true
        spacing: Ui.s1
        Repeater {
            model: root.tabs
            delegate: Button {
                required property var modelData
                visible: modelData.on
                small: true
                kind: root.settings && root.settings.tab === modelData.key ? "primary" : "ghost"
                text: modelData.text
                onClicked: root.settings.tab = modelData.key
            }
        }
    }
    Rectangle { Layout.fillWidth: true; height: 1; color: Skin.c.line }

    // the pages, made once the settings are there
    Loader {
        Layout.fillWidth: true
        active: root.settings !== null
        sourceComponent: Component {
            ColumnLayout {
                spacing: Ui.s3
                // ── Quality ──────────────────────────────────────────────────────
                ColumnLayout {
                    visible: root.settings && root.settings.tab === "quality"
                    Layout.fillWidth: true
                    spacing: Ui.s2
                    FormRow {
                        label: qsTr("youtube.save_as")
                        labelWidth: 140
                        Choice {
                            variable: root.pg.quality.qvars.save_as
                            model: root.pg.quality.choices.saveAs
                            onActivated: root.pg.quality.clicked("save_as")
                        }
                    }
                    FormRow {
                        label: qsTr("youtube.filter")
                        labelWidth: 140
                        Flow {
                            Layout.fillWidth: true
                            spacing: Ui.s3
                            Repeater {
                                model: root.pg.quality.choices.filters
                                delegate: Radio {
                                    required property var modelData
                                    text: modelData.text
                                    value: modelData.value
                                    variable: root.pg.quality.qvars.filter
                                    onToggled: root.pg.quality.clicked("filter")
                                }
                            }
                        }
                    }
                    FormRow {
                        label: qsTr("common.quality")
                        labelWidth: 140
                        Choice {
                            Layout.fillWidth: true
                            model: root.pg.quality.rows
                            enabled: root.pg.quality.listed
                            currentIndex: Math.max(0, model.indexOf(root.pg.quality.chosen))
                            onActivated: function(i) { root.pg.quality.pick(model[i]) }
                        }
                        Label { text: root.pg.quality.qvars.size.value; color: Skin.c.warn }
                    }
                    Hint { text: root.pg.quality.note; Layout.fillWidth: true; visible: text !== "" }
                    Heading { text: qsTr("youtube.download_mode_section"); font.pixelSize: Ui.text }
                    Repeater {
                        model: root.pg.quality.choices.modes
                        delegate: Radio {
                            required property var modelData
                            text: modelData.text
                            value: modelData.value
                            variable: root.pg.quality.qvars.mode
                            onToggled: root.pg.quality.clicked("mode")
                        }
                    }
                }

                // ── Encode ───────────────────────────────────────────────────────
                GridLayout {
                    visible: root.settings && root.settings.tab === "encode"
                    Layout.fillWidth: true
                    columns: width > 700 ? 4 : 2
                    columnSpacing: Ui.s3
                    rowSpacing: Ui.s2
                    Label { text: qsTr("youtube.video_codec") }
                    Choice { variable: root.pg.encode.v.vcodec; model: root.pg.encode.choices.vcodecs }
                    Label { text: qsTr("youtube.audio_codec") }
                    Choice { variable: root.pg.encode.v.acodec; model: root.pg.encode.choices.acodecs }
                    Label { text: qsTr("youtube.container") }
                    Choice { variable: root.pg.encode.v.container; model: root.pg.encode.choices.containers }
                    Label { text: qsTr("youtube.preset") }
                    Choice { variable: root.pg.encode.v.preset; model: root.pg.encode.choices.presets }
                    Label { text: qsTr("common.resolution") }
                    Choice { variable: root.pg.encode.v.res.text; model: root.pg.encode.v.res.labels }
                    Label { text: qsTr("youtube.custom_size"); visible: root.pg.encode.v.res.text.value === root.pg.encode.customLabel }
                    Field { variable: root.pg.encode.v.custom_size; implicitWidth: 120; visible: root.pg.encode.v.res.text.value === root.pg.encode.customLabel }
                    Label { text: qsTr("youtube.crf_0_51") }
                    RowLayout {
                        spacing: Ui.s2
                        Slider { variable: root.pg.encode.v.crf; from: 0; to: 51; step: 1; Layout.preferredWidth: 160 }
                        Field { variable: root.pg.encode.v._crf_typed; implicitWidth: 60; mono: true; onAccepted: root.pg.encode.crf_entered() }
                    }
                    Label { text: qsTr("batch_joiner.lbl_audio") }
                    Choice { variable: root.pg.encode.v.abitrate; model: root.pg.encode.choices.rates }
                    Label { text: qsTr("youtube.sample_rate") }
                    Choice { variable: root.pg.encode.v.sample_rate; model: root.pg.encode.choices.sampleRates }
                }

                // ── Audio only ───────────────────────────────────────────────────
                ColumnLayout {
                    visible: root.settings && root.settings.tab === "audio"
                    Layout.fillWidth: true
                    spacing: Ui.s2
                    FormRow {
                        label: qsTr("tts.audio_format_label")
                        labelWidth: 160
                        Choice { variable: root.pg.audio.v.format; model: root.pg.audio.choices.formats }
                    }
                    FormRow {
                        label: qsTr("youtube.audio_quality")
                        labelWidth: 160
                        Choice { variable: root.pg.audio.v.quality; model: root.pg.audio.choices.qualities }
                    }
                    Check { text: qsTr("youtube.embed_thumbnail"); variable: root.pg.audio.v.thumbnail }
                    Check { text: qsTr("youtube.add_metadata_tags"); variable: root.pg.audio.v.metadata }
                }

                // ── Subtitles and metadata ───────────────────────────────────────
                ColumnLayout {
                    visible: root.settings && root.settings.tab === "subs"
                    Layout.fillWidth: true
                    spacing: Ui.s2
                    ColumnLayout {
                        visible: root.mode !== "audio"
                        Layout.fillWidth: true
                        spacing: Ui.s2
                        Check { text: qsTr("youtube.download_subtitles"); variable: root.pg.subs.v.download }
                        ColumnLayout {
                            enabled: root.pg.subs.v.download.value
                            opacity: enabled ? 1 : 0.5
                            Layout.fillWidth: true
                            Layout.leftMargin: 26
                            spacing: Ui.s2
                            RowLayout {
                                spacing: Ui.s2
                                Label { text: qsTr("common.language") }
                                B.ComboBox {
                                    editable: true
                                    implicitHeight: Ui.control
                                    implicitWidth: 180
                                    model: root.pg.subs.languages
                                    editText: root.pg.subs.v.lang.value
                                    onEditTextChanged: if (editText !== root.pg.subs.v.lang.value) root.pg.subs.v.lang.value = editText
                                    onActivated: function(i) { root.pg.subs.v.lang.value = model[i] }
                                }
                                Check { text: qsTr("youtube.include_auto_generated"); variable: root.pg.subs.v.auto }
                            }
                            RowLayout {
                                spacing: Ui.s2
                                Label { text: qsTr("common.format") }
                                Choice { variable: root.pg.subs.v.format; model: ["srt", "vtt", "ass"]; implicitWidth: 110 }
                            }
                            Flow {
                                Layout.fillWidth: true
                                spacing: Ui.s4
                                Check { text: qsTr("youtube.embed_subtitles_in_container"); variable: root.pg.subs.v.embed }
                                Check { text: qsTr("youtube.burn_into_video_hardcode"); variable: root.pg.subs.v.burn; visible: root.mode === "encode" }
                            }
                        }
                        Rectangle { Layout.fillWidth: true; height: 1; color: Skin.c.line }
                    }
                    Heading { text: qsTr("youtube.metadata_extra"); font.pixelSize: Ui.text }
                    Flow {
                        Layout.fillWidth: true
                        spacing: Ui.s4
                        Check { text: qsTr("youtube.embed_chapters"); variable: root.pg.subs.v.chapters }
                        Check { text: qsTr("youtube.embed_video_metadata"); variable: root.pg.subs.v.tags }
                    }
                }

                // ── SponsorBlock ─────────────────────────────────────────────────
                ColumnLayout {
                    visible: root.settings && root.settings.tab === "sponsor"
                    Layout.fillWidth: true
                    spacing: Ui.s2
                    Heading { text: qsTr("youtube.skip_remove_these_segment_types"); font.pixelSize: Ui.text }
                    Flow {
                        Layout.fillWidth: true
                        spacing: Ui.s4
                        Repeater {
                            model: root.pg.sponsor.segmentList
                            delegate: Check {
                                required property var modelData
                                text: modelData.text
                                variable: modelData.var
                            }
                        }
                    }
                    RowLayout {
                        spacing: Ui.s3
                        Label { text: qsTr("youtube.action") }
                        Radio { text: qsTr("youtube.remove_segments"); value: "remove"; variable: root.pg.sponsor.v.action }
                        Radio { text: qsTr("youtube.mark_as_chapters"); value: "mark"; variable: root.pg.sponsor.v.action }
                    }
                }

                // ── Playlists ────────────────────────────────────────────────────
                ColumnLayout {
                    visible: root.settings && root.settings.tab === "playlists"
                    Layout.fillWidth: true
                    spacing: Ui.s2
                    FormRow {
                        label: qsTr("downloader.only_these_videos")
                        labelWidth: 200
                        Field { variable: root.pg.playlists.v.items; implicitWidth: 220 }
                    }
                    Hint {
                        text: qsTr("downloader.only_these_videos_hint")
                        color: root.pg.playlists.readable ? Skin.c.textDim : Skin.c.bad
                        Layout.fillWidth: true
                    }
                    Check { text: qsTr("downloader.skip_videos_downloaded_before"); variable: root.pg.playlists.v.skip_before }
                    Hint { text: qsTr("downloader.skip_videos_downloaded_before_hint"); Layout.fillWidth: true }
                }

                // ── Network ──────────────────────────────────────────────────────
                GridLayout {
                    visible: root.settings && root.settings.tab === "network"
                    Layout.fillWidth: true
                    columns: 2
                    columnSpacing: Ui.s3
                    rowSpacing: Ui.s2
                    Label { text: qsTr("youtube.username") }
                    Field { variable: root.pg.network.v.username; Layout.fillWidth: true }
                    Label { text: qsTr("youtube.password") }
                    Field { variable: root.pg.network.v.password; Layout.fillWidth: true; echoMode: TextInput.Password }
                    Label { text: qsTr("youtube.rate_limit") }
                    ColumnLayout {
                        spacing: 2
                        Field { variable: root.pg.network.v.rate_limit; implicitWidth: 140 }
                        Hint { text: qsTr("youtube.e_g_1m_500k_leave_blank_for_unlimited") }
                    }
                    Label { text: qsTr("youtube.proxy") }
                    ColumnLayout {
                        spacing: 2
                        Layout.fillWidth: true
                        Field { variable: root.pg.network.v.proxy; Layout.fillWidth: true }
                        Hint { text: qsTr("youtube.e_g_socks5_127_0_0_1_1080") }
                    }
                    Item { width: 1; height: 1 }
                    Check { text: qsTr("youtube.use_aria2c_fast_external_downloader_requires_ari"); variable: root.pg.network.v.aria2c; Layout.fillWidth: true }
                    Label { text: qsTr("youtube.custom_yt_dlp_args") }
                    ColumnLayout {
                        spacing: 2
                        Layout.fillWidth: true
                        Field { variable: root.pg.network.v.custom; Layout.fillWidth: true; mono: true }
                        Hint { text: qsTr("youtube.e_g_write_comments_dateafter_now_7days"); Layout.fillWidth: true }
                    }
                }

                // ── Sign-in & bot checks ─────────────────────────────────────────
                DownloaderLogin {
                    visible: root.settings && root.settings.tab === "login"
                    Layout.fillWidth: true
                    login: root.pg.login
                }
            }
        }
    }
}
