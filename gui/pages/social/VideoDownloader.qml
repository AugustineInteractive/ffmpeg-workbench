import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Video Downloader: a link read, its video (or sound) downloaded, as chosen.
PageView {
    id: root
    subtitle: qsTr("youtube.tab_description")

    // downloads bypassing Tor (Tails, Settings → Network): said plainly
    Rectangle {
        visible: page.direct
        Layout.fillWidth: true
        implicitHeight: bannerText.implicitHeight + Ui.s3 * 2
        radius: Ui.radius
        color: Skin.c.bad
        Text {
            id: bannerText
            anchors.fill: parent
            anchors.margins: Ui.s3
            text: qsTr("youtube.direct_connection_not_anonymous_downloads_are_by")
            color: "#FFFFFF"
            font.pixelSize: Ui.text
            font.weight: Font.Bold
            wrapMode: Text.Wrap
        }
    }

    // the third-party tool and the person's responsibility (always shown)
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: notice.implicitHeight + Ui.s3 * 2
        radius: Ui.radius
        color: Skin.c.warnSoft
        border.color: Skin.c.warn
        ColumnLayout {
            id: notice
            anchors.fill: parent
            anchors.margins: Ui.s3
            spacing: Ui.s1
            RowLayout {
                spacing: Ui.s2
                Icon { name: "alert-triangle"; size: 16; color: Skin.c.warn }
                Label { text: qsTr("youtube.important_notice_third_party_tool_user_responsib"); color: Skin.c.warn; font.weight: Font.Bold; Layout.fillWidth: true }
            }
            Hint { text: qsTr("youtube.disclaimer_body"); Layout.fillWidth: true }
        }
    }

    // the link
    Section {
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Label { text: qsTr("youtube.url"); font.weight: Font.DemiBold }
            Field {
                id: linkField
                Layout.fillWidth: true
                variable: page.parts.link.urlVar
                placeholderText: "https://"
                onAccepted: page.fetch()
                Keys.onPressed: function(e) { if (e.matches(StandardKey.Paste)) page.pasted() }
            }
            Check { text: qsTr("youtube.playlist"); variable: page.parts.link.playlistVar }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { kind: "primary"; iconName: "search"; text: page.parts.link.fetchText; enabled: page.parts.link.usable.fetch; onClicked: page.fetch() }
            Button { iconName: "play"; text: page.parts.link.previewText; enabled: page.parts.link.usable.preview; onClicked: page.parts.live.preview() }
            Button { iconName: "globe"; text: qsTr("youtube.browser"); onClicked: page.parts.live.open_browser() }
            Button { kind: "danger"; iconName: "circle-dot"; text: page.parts.link.recordText; enabled: page.parts.link.usable.record; onClicked: page.parts.live.record() }
        }
    }

    // what the link is
    Section {
        iconName: "info"
        title: qsTr("youtube.video_info")
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s4
            Rectangle {
                Layout.preferredWidth: 256
                Layout.preferredHeight: 144
                Layout.alignment: Qt.AlignTop
                radius: Ui.radiusSmall
                color: "#0A0A0A"
                border.color: Skin.c.line
                clip: true
                Image {
                    anchors.fill: parent
                    anchors.margins: 1
                    source: page.parts.facts.picture
                    fillMode: Image.PreserveAspectFit
                    cache: false
                    asynchronous: true
                }
                Text {
                    anchors.centerIn: parent
                    width: parent.width - Ui.s4
                    visible: page.parts.facts.picture === ""
                    text: page.parts.facts.message
                    color: "#8A8A8A"
                    font.pixelSize: Ui.textSmall
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                }
            }
            ColumnLayout {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignTop
                spacing: Ui.s1
                GridLayout {
                    Layout.fillWidth: true
                    columns: 2
                    columnSpacing: Ui.s3
                    rowSpacing: Ui.s1
                    Label { text: qsTr("youtube.title"); dim: true }
                    Label { text: page.parts.facts.factVars.title.value; Layout.fillWidth: true; font.weight: Font.DemiBold }
                    Label { text: qsTr("youtube.duration"); dim: true }
                    Label { text: page.parts.facts.factVars.duration.value; Layout.fillWidth: true }
                    Label { text: qsTr("youtube.channel"); dim: true }
                    Label { text: page.parts.facts.factVars.channel.value; Layout.fillWidth: true }
                    Label { text: qsTr("youtube.views"); dim: true }
                    Label { text: page.parts.facts.factVars.views.value; Layout.fillWidth: true }
                }
                Rectangle {
                    visible: page.parts.facts.factVars.live.value !== ""
                    implicitWidth: liveText.implicitWidth + Ui.s3
                    implicitHeight: 22
                    radius: 11
                    color: Skin.c.bad
                    Text { id: liveText; anchors.centerIn: parent; text: page.parts.facts.factVars.live.value; color: "#FFFFFF"; font.pixelSize: Ui.textSmall; font.weight: Font.Bold }
                }
                Button { iconName: "image-down"; text: qsTr("youtube.save_thumbnail"); onClicked: page.parts.facts.save_thumbnail() }
            }
        }
    }

    DownloaderSettings { settings: page.parts.settings; Layout.fillWidth: true }

    // only a part of the video
    Section {
        iconName: "scissors"
        title: qsTr("youtube.time_range")
        GridLayout {
            Layout.fillWidth: true
            columns: width > 760 ? 2 : 1
            columnSpacing: Ui.s4
            ColumnLayout {
                Layout.alignment: Qt.AlignTop
                Layout.fillWidth: true
                spacing: Ui.s2
                Check { text: qsTr("youtube.trim_section_only"); variable: page.parts.time_range.trimVar }
                RowLayout {
                    enabled: page.parts.time_range.trimVar.value
                    opacity: enabled ? 1 : 0.5
                    spacing: Ui.s2
                    Label { text: qsTr("youtube.from") }
                    SpanFields { span: page.parts.time_range.span_part }
                    Hint { text: qsTr("youtube.hh_mm_ss") }
                }
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: Ui.s1
                Hint { text: qsTr("youtube.chapters_click_to_set_trim_range") }
                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 110
                    radius: Ui.radiusSmall
                    color: Skin.c.field
                    border.color: Skin.c.line
                    ListView {
                        anchors.fill: parent
                        anchors.margins: 2
                        clip: true
                        model: page.parts.time_range.chapterRows
                        B.ScrollBar.vertical: B.ScrollBar {}
                        delegate: Rectangle {
                            id: chap
                            required property string modelData
                            required property int index
                            width: ListView.view.width
                            height: 24
                            color: chapHover.hovered ? Skin.c.accentSoft : "transparent"
                            HoverHandler { id: chapHover }
                            TapHandler { onTapped: page.parts.time_range.pick_chapter(chap.index) }
                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                x: Ui.s2
                                text: chap.modelData
                                color: Skin.c.fieldText
                                font.family: Ui.mono
                                font.pixelSize: Ui.textSmall
                            }
                        }
                    }
                }
            }
        }
    }

    // where it goes, and going
    Section {
        OutputRow { box: page.parts.save_to.box; label: qsTr("youtube.save_to") }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button {
                kind: "primary"
                iconName: "download"
                text: page.parts.downloads.buttonText
                enabled: !page.parts.downloads.running
                implicitHeight: 44
                Layout.preferredWidth: Math.max(220, implicitWidth)
                onClicked: page.start_download()
            }
            Button { kind: "danger"; iconName: "square"; text: qsTr("youtube.cancel"); enabled: page.parts.downloads.running || page.parts.batch.busy; onClicked: page.cancel() }
            Button { iconName: "list-plus"; text: qsTr("youtube.batch_mode"); onClicked: page.toggle_batch() }
            Item { Layout.fillWidth: true }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s3
            Progress { Layout.fillWidth: true; value: page.parts.progress.value }
            Label { text: page.parts.progress.statusVar.value; color: Skin.c.warn; Layout.preferredWidth: 300; elide: Text.ElideRight; wrapMode: Text.NoWrap }
        }
    }

    DownloaderBatch { batch: page.parts.batch; visible: page.parts.batch.shown; Layout.fillWidth: true }

    LogView { Layout.fillWidth: true; log: page.log; lines: 6 }

    DownloaderHistory { history: page.parts.history; Layout.fillWidth: true }
}
