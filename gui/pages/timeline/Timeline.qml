import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Timeline Editor: clips, pictures, titles and music on tracks, previewed at the
// playhead or played live, rendered in one go.
PageView {
    id: root
    function tip(name) { return page ? page.tip(name) : "" }
    subtitle: qsTr("timeline.subtitle")
    maxWidth: 1800

    component ToolButton: Button {
        property string does: ""
        small: true
        onClicked: root.page.act(does)
        B.ToolTip.text: root.tip(does)
    }
    component Gap: Rectangle { width: 1; height: 22; color: Skin.c.line }
    // a button's name without the marks 1.4 drew before it ("T+ Add text", "⧉ Copy")
    function bare(text) { return text.replace(/^(T\+)?[\s+⧉↓↑⇤↔▾]*/, "").replace(/\s*▾\s*$/, "") }

    // the last session's timeline, not saved: bring it back?
    Rectangle {
        Layout.fillWidth: true
        visible: page.restoreOffered
        implicitHeight: restoreRow.implicitHeight + Ui.s3 * 2
        radius: Ui.radius
        color: Skin.c.warnSoft
        border.color: Skin.c.warn
        RowLayout {
            id: restoreRow
            anchors.fill: parent
            anchors.margins: Ui.s3
            spacing: Ui.s3
            Icon { name: "history"; color: Skin.c.warn }
            Label { text: qsTr("timeline.restore_q"); Layout.fillWidth: true }
            Button { small: true; kind: "primary"; iconName: "rotate-ccw"; text: qsTr("timeline.restore"); onClicked: page.act("restore") }
            Button { small: true; iconName: "x"; text: qsTr("timeline.discard"); onClicked: page.act("discard") }
        }
    }

    // the project and every edit
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: bar.implicitHeight + Ui.s3 * 2
        radius: Ui.radius
        color: Skin.c.card
        border.color: Skin.c.line
        ColumnLayout {
            id: bar
            anchors.fill: parent
            anchors.margins: Ui.s3
            spacing: Ui.s2
            Flow {
                Layout.fillWidth: true
                spacing: Ui.s1
                ToolButton { does: "new"; iconName: "file-plus"; text: qsTr("timeline.new") }
                ToolButton { does: "open"; iconName: "folder-open"; text: qsTr("timeline.open") }
                ToolButton { does: "save"; iconName: "save"; text: qsTr("timeline.save") }
                Gap {}
                ToolButton { does: "undo"; iconName: "undo-2"; text: qsTr("timeline.undo") }
                ToolButton { does: "redo"; iconName: "redo-2"; text: qsTr("timeline.redo") }
                Gap {}
                ToolButton { does: "add_text"; iconName: "type"; text: root.bare(qsTr("timeline.add_text")) }
                ToolButton { does: "split"; iconName: "scissors"; text: qsTr("timeline.split") }
                ToolButton { does: "copy"; iconName: "copy"; text: root.bare(qsTr("timeline.copy")) }
                ToolButton { does: "paste"; iconName: "clipboard-paste"; text: qsTr("timeline.paste") }
                ToolButton { does: "duplicate"; iconName: "copy-plus"; text: root.bare(qsTr("timeline.duplicate")) }
                ToolButton { does: "delete"; iconName: "trash-2"; text: qsTr("timeline.delete") }
                ToolButton { does: "ripple_delete"; iconName: "arrow-left-to-line"; text: qsTr("timeline.ripple_delete") }
                ToolButton { does: "close_gaps"; iconName: "fold-horizontal"; text: qsTr("timeline.close_gaps") }
                ToolButton { does: "detach_audio"; iconName: "unlink"; text: root.bare(qsTr("timeline.detach_audio")) }
                Gap {}
                Button {
                    id: trackButton
                    small: true
                    iconName: "list-plus"
                    text: root.bare(qsTr("timeline.add_track"))
                    onClicked: trackMenu.open()
                    B.Menu {
                        id: trackMenu
                        y: trackButton.height
                        B.MenuItem { text: qsTr("timeline.track_overlay"); onTriggered: page.act("track_overlay") }
                        B.MenuItem { text: qsTr("timeline.track_text"); onTriggered: page.act("track_text") }
                        B.MenuItem { text: qsTr("timeline.track_music"); onTriggered: page.act("track_music") }
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: Ui.s2
                Label { text: qsTr("timeline.picture"); dim: true }
                Choice { variable: page.vars.size_var; model: page.sizeChoices; implicitWidth: 140 }
                Choice { variable: page.vars.fps_var; model: page.rateChoices; implicitWidth: 90 }
                Label { text: "fps"; dim: true }
                Item { Layout.fillWidth: true }
                Icon { name: "clapperboard"; size: 14; color: Skin.c.textDim }
                Label {
                    text: page.projectName
                    dim: true
                    elide: Text.ElideMiddle
                    wrapMode: Text.NoWrap
                    Layout.maximumWidth: 360
                }
            }
        }
    }

    // the media, the picture, the chosen clip
    GridLayout {
        id: top
        Layout.fillWidth: true
        columns: width >= 940 ? 3 : 2
        columnSpacing: Ui.s4
        rowSpacing: Ui.s4
        MediaList {
            page: root.page
            Layout.preferredWidth: 190
            Layout.fillWidth: false
            Layout.fillHeight: true
            Layout.alignment: Qt.AlignTop
        }
        Rectangle {
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignTop
            implicitHeight: screen.implicitHeight + Ui.s4 * 2
            radius: Ui.radius
            color: Skin.c.card
            border.color: Skin.c.line
            TimelineScreen {
                id: screen
                page: root.page
                anchors.fill: parent
                anchors.margins: Ui.s4
            }
        }
        ClipSettings {
            page: root.page
            Layout.columnSpan: top.columns === 3 ? 1 : 2
            Layout.preferredWidth: top.columns === 3 ? 350 : -1
            Layout.fillWidth: top.columns !== 3
            Layout.alignment: Qt.AlignTop
        }
    }

    KeyframePanel {
        keys: page ? page.parts.inspector.keys : null
        visible: page !== null && page.parts.inspector.hasKeys
    }

    TrackView {
        Layout.fillWidth: true
        Layout.preferredHeight: Math.max(implicitHeight, 200)
        page: root.page
        following: page !== null && page.parts.player.isPlaying
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("timeline.render"); iconName: "clapperboard" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 4 }
}
