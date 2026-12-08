import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// Auto Highlights: the liveliest moments found, listed best first, watched,
// then saved as clips, joined into a reel, or sent to the Shortifier / Timeline.
PageView {
    id: root
    subtitle: qsTr("toolinfo.auto_highlights")
    readonly property bool wide: width > 860

    Section {
        FileRow { box: page.parts.video_row; label: qsTr("common.source_video") }
    }

    Section {
        iconName: "sparkles"
        title: qsTr("highlights.what")
        GridLayout {
            Layout.fillWidth: true
            columns: root.wide ? 2 : 1
            columnSpacing: Ui.s5
            Slider { Layout.fillWidth: true; label: qsTr("highlights.length"); variable: page.vars.length_var; from: 5; to: 180; step: 1; suffix: " s" }
            Slider { Layout.fillWidth: true; label: qsTr("highlights.count"); variable: page.vars.count_var; from: 1; to: 30; step: 1 }
        }
        Check { Layout.fillWidth: true; text: qsTr("highlights.sentences"); variable: page.vars.speech_var }
    }

    RenderButton { page: root.page; text: qsTr("highlights.find"); iconName: "sparkles"; showFolder: false }

    GridLayout {
        Layout.fillWidth: true
        columns: root.wide ? 2 : 1
        columnSpacing: Ui.s4
        rowSpacing: Ui.s4

        // the moments found, best first
        Rectangle {
            id: listBox
            Layout.fillWidth: true
            Layout.preferredHeight: 300
            Layout.minimumWidth: 300
            radius: Ui.radius
            color: Skin.c.card
            border.color: Skin.c.line
            clip: true
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 1
                spacing: 0
                // the column heads
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: 32
                    color: Skin.c.raised
                    radius: Ui.radius
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: Ui.s3
                        anchors.rightMargin: Ui.s3
                        spacing: Ui.s3
                        Label { text: "#"; dim: true; Layout.preferredWidth: 24; font.pixelSize: Ui.textSmall }
                        Label { text: qsTr("highlights.at"); dim: true; Layout.preferredWidth: 150; font.pixelSize: Ui.textSmall; elide: Text.ElideRight; wrapMode: Text.NoWrap }
                        Label { text: qsTr("highlights.length_col"); dim: true; Layout.preferredWidth: 56; font.pixelSize: Ui.textSmall; elide: Text.ElideRight; wrapMode: Text.NoWrap }
                        Label { text: qsTr("highlights.why"); dim: true; Layout.fillWidth: true; font.pixelSize: Ui.textSmall; elide: Text.ElideRight; wrapMode: Text.NoWrap }
                    }
                }
                ListView {
                    id: list
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    model: page.rows
                    boundsBehavior: Flickable.StopAtBounds
                    B.ScrollBar.vertical: B.ScrollBar {}
                    delegate: Rectangle {
                        id: row
                        required property var modelData
                        required property int index
                        readonly property bool chosen: page.chosenRows.indexOf(index) >= 0
                        width: ListView.view.width
                        height: 34
                        color: chosen ? Skin.c.accentSoft : hov.hovered ? Skin.c.cardHover : "transparent"
                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: Ui.s3
                            anchors.rightMargin: Ui.s3
                            spacing: Ui.s3
                            Label { text: row.modelData.n; dim: true; Layout.preferredWidth: 24; font.family: Ui.mono }
                            Label { text: row.modelData.at; Layout.preferredWidth: 150; font.family: Ui.mono; wrapMode: Text.NoWrap }
                            Label { text: row.modelData.length; Layout.preferredWidth: 56; font.family: Ui.mono; wrapMode: Text.NoWrap }
                            Label { text: row.modelData.why; Layout.fillWidth: true; elide: Text.ElideRight; wrapMode: Text.NoWrap; color: row.chosen ? Skin.c.accent : Skin.c.text }
                        }
                        HoverHandler { id: hov }
                        TapHandler {
                            onTapped: function(point) {
                                page.pick(row.index, (point.modifiers & Qt.ControlModifier) !== 0,
                                          (point.modifiers & Qt.ShiftModifier) !== 0)
                            }
                            onDoubleTapped: page.play()
                        }
                    }
                }
            }
            Hint {
                anchors.centerIn: parent
                width: parent.width - Ui.s6 * 2
                horizontalAlignment: Text.AlignHCenter
                visible: list.count === 0
                text: qsTr("highlights.pick_first")
            }
        }

        Preview {
            Layout.fillWidth: true
            Layout.preferredHeight: root.wide ? 300 : width * 9 / 16
            Layout.preferredWidth: root.wide ? 420 : -1
            preview: page.parts.preview
        }
    }

    // what to do with the chosen moments
    Flow {
        Layout.fillWidth: true
        spacing: Ui.s2
        Button { text: qsTr("highlights.play"); iconName: "play"; onClicked: page.play() }
        Button { text: qsTr("highlights.save"); iconName: "save"; onClicked: page.saveClips() }
        Button { text: qsTr("highlights.reel"); iconName: "film"; onClicked: page.make_reel() }
        Button { text: qsTr("highlights.short"); iconName: "smartphone"; onClicked: page.to_shortifier() }
        Button { text: qsTr("highlights.timeline"); iconName: "clapperboard"; onClicked: page.to_timeline() }
        Button { text: qsTr("common.open_folder"); iconName: "folder-open"; kind: "ghost"; onClicked: page.openFolder("") }
    }

    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
