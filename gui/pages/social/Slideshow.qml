import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// Slideshow Maker: photos, GIFs, clips and title cards into one video.
PageView {
    id: root
    subtitle: qsTr("slideshow.photos_gifs_video_clips_and_title_cards")
    readonly property var editor: page.parts._editor
    readonly property var show: page.parts._show
    readonly property var music: page.parts._music
    headerExtra: Button {
        iconName: "dices"
        text: qsTr("common.surprise_me")
        onClicked: page.surprise()
    }

    // ── the slides ──────────────────────────────────────────────────────
    Section {
        iconName: "images"
        title: qsTr("tab.slideshow_maker")
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s3
            Rectangle {
                id: slideBox
                readonly property bool wide: width > 620
                Layout.fillWidth: true
                Layout.preferredHeight: 320
                Layout.alignment: Qt.AlignTop
                clip: true
                radius: Ui.radiusSmall
                color: Skin.c.field
                border.width: dropper.containsDrag ? 2 : 1
                border.color: dropper.containsDrag ? Skin.c.focus : Skin.c.line
                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 2
                    spacing: 0
                    // the headings
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 26
                        Layout.leftMargin: Ui.s2
                        Layout.rightMargin: Ui.s2
                        spacing: Ui.s2
                        component Head: Text { color: Skin.c.textDim; font.pixelSize: Ui.textSmall; font.weight: Font.DemiBold; elide: Text.ElideRight }
                        Head { text: "#"; Layout.preferredWidth: 26 }
                        Item { Layout.preferredWidth: 46 }
                        Head { text: qsTr("slideshow.col_slide"); Layout.preferredWidth: 120; Layout.fillWidth: true }
                        Head { text: qsTr("slideshow.col_kind"); Layout.preferredWidth: 54 }
                        Head { text: qsTr("slideshow.col_time"); Layout.preferredWidth: 60 }
                        Head { text: qsTr("slideshow.transition_after"); Layout.preferredWidth: 170; visible: slideBox.wide }
                        Head { text: qsTr("slideshow.caption"); Layout.preferredWidth: 120; visible: slideBox.wide }
                    }
                    Rectangle { Layout.fillWidth: true; height: 1; color: Skin.c.line }
                    ListView {
                        id: list
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        clip: true
                        model: page.rows
                        B.ScrollBar.vertical: B.ScrollBar {}
                        delegate: Rectangle {
                            required property var modelData
                            required property int index
                            width: ListView.view.width
                            height: 40
                            color: modelData.chosen ? Skin.c.accentSoft : (rowHover.hovered ? Skin.c.cardHover : "transparent")
                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: Ui.s2
                                anchors.rightMargin: Ui.s2
                                spacing: Ui.s2
                                Text { text: modelData.n; color: Skin.c.textDim; font.family: Ui.mono; font.pixelSize: Ui.textSmall; Layout.preferredWidth: 26 }
                                Rectangle {
                                    Layout.preferredWidth: 46; Layout.preferredHeight: 32
                                    radius: 3
                                    color: Skin.c.raised
                                    clip: true
                                    Image { anchors.fill: parent; source: modelData.thumb; fillMode: Image.PreserveAspectCrop; asynchronous: true; sourceSize.width: 96 }
                                    Icon {
                                        anchors.centerIn: parent
                                        visible: modelData.thumb === ""
                                        name: modelData.code === "video" ? "film" : "type"
                                        size: 16
                                        color: Skin.c.textDim
                                    }
                                }
                                Text { text: modelData.name; color: Skin.c.text; font.pixelSize: Ui.textSmall; elide: Text.ElideMiddle; Layout.fillWidth: true; Layout.preferredWidth: 120 }
                                Text { text: modelData.kind; color: Skin.c.textDim; font.pixelSize: Ui.textSmall; Layout.preferredWidth: 54 }
                                Text { text: modelData.time; color: Skin.c.text; font.family: Ui.mono; font.pixelSize: Ui.textSmall; Layout.preferredWidth: 60 }
                                Text { text: modelData.trans; color: Skin.c.textDim; font.pixelSize: Ui.textSmall; elide: Text.ElideRight; Layout.preferredWidth: 170; visible: slideBox.wide }
                                Text { text: modelData.caption; color: Skin.c.text; font.pixelSize: Ui.textSmall; elide: Text.ElideRight; Layout.preferredWidth: 120; visible: slideBox.wide }
                            }
                            HoverHandler { id: rowHover }
                            MouseArea { anchors.fill: parent; onClicked: page.choose(index) }
                        }
                        Keys.onUpPressed: page.choose(Math.max(0, page.chosen - 1))
                        Keys.onDownPressed: page.choose(Math.min(page.rows.length - 1, page.chosen + 1))
                        Keys.onDeletePressed: page.remove()
                    }
                }
                Column {
                    anchors.centerIn: parent
                    visible: page.rows.length === 0
                    spacing: Ui.s2
                    Icon { anchors.horizontalCenter: parent.horizontalCenter; name: "images"; size: 32; color: Skin.c.textDim }
                    Hint { text: qsTr("slideshow.drop_here"); anchors.horizontalCenter: parent.horizontalCenter }
                }
                DropArea {
                    id: dropper
                    anchors.fill: parent
                    onDropped: function(e) { if (e.hasUrls) { page.drop(e.urls); e.acceptProposedAction() } }
                }
            }
            ColumnLayout {
                Layout.alignment: Qt.AlignTop
                Layout.fillWidth: false
                Layout.preferredWidth: 190
                spacing: Ui.s1
                component Side: Button { Layout.fillWidth: true; small: true }
                Side { iconName: "image-plus"; text: qsTr("slideshow.add_photos_videos"); onClicked: page.add_files() }
                Side { iconName: "folder-plus"; text: qsTr("slideshow.add_folder"); onClicked: page.add_folder() }
                Side { iconName: "type"; text: qsTr("slideshow.add_title_card"); onClicked: page.add_card() }
                Side { iconName: "arrow-up"; text: qsTr("slideshow.up"); onClicked: page.move(-1) }
                Side { iconName: "arrow-down"; text: qsTr("slideshow.down").replace("⬇", "").trim(); onClicked: page.move(1) }
                Side { iconName: "trash-2"; text: qsTr("slideshow.remove"); onClicked: page.remove() }
                Side { iconName: "eraser"; text: qsTr("slideshow.clear"); onClicked: page.clear() }
                Side { iconName: "arrow-down-a-z"; text: qsTr("slideshow.sort_by_name"); onClicked: page.sort_name() }
                Side { iconName: "calendar-clock"; text: qsTr("slideshow.sort_by_date"); onClicked: page.sort_date() }
                Side { iconName: "shuffle"; text: qsTr("slideshow.shuffle"); onClicked: page.shuffle() }
                Label { text: page.countText; dim: true; Layout.alignment: Qt.AlignHCenter }
            }
        }
    }

    // ── the chosen slide ────────────────────────────────────────────────
    Section {
        iconName: "square-pen"
        title: qsTr("slideshow.selected_slide")
        enabled: page.chosen >= 0
        opacity: enabled ? 1 : 0.5
        FormRow {
            label: qsTr("slideshow.caption")
            labelWidth: 130
            Field { variable: root.editor.vars.caption; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("slideshow.time_s")
            labelWidth: 130
            Field {
                variable: root.editor.vars.seconds; implicitWidth: 70; mono: true
                B.ToolTip.text: qsTr("slideshow.empty_as_the_slideshow_videos_the_length")
                B.ToolTip.visible: hovered
                B.ToolTip.delay: 600
            }
            Label { text: qsTr("slideshow.transition_after"); Layout.leftMargin: Ui.s3 }
            Choice { variable: root.editor.vars.transition; model: root.editor.lists.transitions; Layout.fillWidth: true }
            Button { iconName: "play"; text: qsTr("youtube.preview"); onClicked: page.preview_transition() }
        }
        FormRow {
            visible: root.editor.kind === "photo"
            label: qsTr("slideshow.motion")
            labelWidth: 130
            Choice { variable: root.editor.vars.motion; model: root.editor.lists.motions }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            visible: root.editor.kind === "video"
            label: qsTr("slideshow.part")
            labelWidth: 130
            SpanFields { span: root.editor.span }
            Check { text: qsTr("slideshow.keep_its_sound"); variable: root.editor.vars.sound }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            visible: root.editor.kind === "card"
            label: qsTr("chapter_markers.title")
            labelWidth: 130
            Field { variable: root.editor.vars.cardTitle; Layout.fillWidth: true }
            Label { text: qsTr("slideshow.subtitle_2") }
            Field { variable: root.editor.vars.cardSubtitle; Layout.fillWidth: true }
            ColourButton { colour: root.editor.colour }
        }
    }

    // ── the slideshow's own settings ────────────────────────────────────
    Section {
        iconName: "presentation"
        title: qsTr("slideshow.slideshow")
        FormRow {
            label: qsTr("slideshow.seconds_per_slide")
            labelWidth: 150
            Field { variable: root.show.vars.seconds; implicitWidth: 70; mono: true }
            Label { text: qsTr("slideshow.transition_s"); Layout.leftMargin: Ui.s3 }
            Field { variable: root.show.vars.transSeconds; implicitWidth: 70; mono: true }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("slideshow.transition")
            labelWidth: 150
            Choice { variable: root.show.vars.transition; model: root.show.lists.transitions; Layout.fillWidth: true }
            Label { text: qsTr("slideshow.motion") }
            Choice { variable: root.show.vars.motion; model: root.show.lists.motions }
        }
        FormRow {
            label: qsTr("slideshow.framing")
            labelWidth: 150
            Choice { variable: root.show.vars.fit; model: root.show.lists.fits }
            Slider { label: qsTr("slideshow.motion_amount"); variable: root.show.vars.zoom; from: 1.05; to: 1.6; step: 0.05; Layout.fillWidth: true }
            Label { text: qsTr("slideshow.bars_colour") }
            ColourButton { colour: root.show.barsColour }
        }
        FormRow {
            label: qsTr("hard_subber.size_label")
            labelWidth: 150
            Choice { variable: root.show.vars.size; model: root.show.lists.sizes }
            Label { text: "FPS" }
            Choice { variable: root.show.vars.fps; model: root.show.lists.fps; implicitWidth: 90 }
            Item { Layout.fillWidth: true }
        }
        Check { text: qsTr("slideshow.fade_in_and_out"); variable: root.show.vars.fadeEnds; Layout.fillWidth: true }
        FormRow {
            label: qsTr("slideshow.captions")
            labelWidth: 150
            Check { text: qsTr("slideshow.show"); variable: root.show.vars.captions }
            Choice { variable: root.show.vars.font; model: root.show.lists.fonts; enabled: root.show.vars.captions.value }
            Choice { variable: root.show.vars.place; model: root.show.lists.places; enabled: root.show.vars.captions.value }
            Item { Layout.fillWidth: true }
        }
    }

    // ── music ───────────────────────────────────────────────────────────
    Section {
        iconName: "music"
        title: qsTr("slideshow.music_optional")
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: Math.max(1, Math.min(4, root.music.rows.length)) * 28 + 4
                radius: Ui.radiusSmall
                color: Skin.c.field
                border.color: Skin.c.line
                ListView {
                    anchors.fill: parent
                    anchors.margins: 2
                    clip: true
                    model: root.music.rows
                    delegate: Rectangle {
                        required property var modelData
                        required property int index
                        width: ListView.view.width
                        height: 28
                        radius: 3
                        color: modelData.chosen ? Skin.c.accentSoft : "transparent"
                        Text { anchors.fill: parent; anchors.leftMargin: Ui.s2; verticalAlignment: Text.AlignVCenter; text: modelData.text; color: Skin.c.text; font.pixelSize: Ui.textSmall; elide: Text.ElideMiddle }
                        MouseArea { anchors.fill: parent; onClicked: root.music.choose(index) }
                    }
                }
            }
            Button { iconName: "plus"; text: qsTr("slideshow.add_music"); onClicked: root.music.add() }
            Button { iconName: "arrow-up"; onClicked: root.music.move(-1) }
            Button { iconName: "arrow-down"; onClicked: root.music.move(1) }
            Button { iconName: "trash-2"; onClicked: root.music.remove() }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s3
            Row { spacing: Ui.s2; Label { text: qsTr("slideshow.start_the_first_track_at"); anchors.verticalCenter: parent.verticalCenter } MomentField { moment: root.music.startAt } }
            Slider { label: qsTr("slideshow.volume_label"); variable: root.music.vars.volume; from: 0.1; to: 1.5; step: 0.05; width: 200 }
            Row { spacing: Ui.s2; Label { text: qsTr("slideshow.fade_in_s"); anchors.verticalCenter: parent.verticalCenter } Field { variable: root.music.vars.fadeIn; implicitWidth: 60; mono: true } }
            Row { spacing: Ui.s2; Label { text: qsTr("slideshow.fade_out_s"); anchors.verticalCenter: parent.verticalCenter } Field { variable: root.music.vars.fadeOut; implicitWidth: 60; mono: true } }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s4
            component Tip: Check {
                property string tip: ""
                B.ToolTip.text: tip
                B.ToolTip.visible: hovered
                B.ToolTip.delay: 600
            }
            Tip { text: qsTr("slideshow.quieter_while_a_video_clip_speaks"); variable: root.music.vars.duck; tip: qsTr("slideshow.duck_tip") }
            Tip { text: qsTr("slideshow.fit_the_slideshow_to_the_music"); variable: root.music.vars.fit; tip: qsTr("slideshow.fit_tip") }
            Tip { text: qsTr("slideshow.change_slides_on_the_beat"); variable: root.music.vars.onBeat; tip: qsTr("slideshow.on_beat_tip") }
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("slideshow.create_slideshow"); iconName: "presentation" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
