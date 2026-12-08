import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// The timeline at the playhead (gui/pages/timeline/playback.py): the frame the
// export will have there, or the project playing live with its sound.
ColumnLayout {
    id: root
    function tip(name) { return page ? page.tip(name) : "" }
    property var page: null
    readonly property var player: page ? page.parts.player : null
    readonly property var tracks: page ? page.parts.canvas : null
    readonly property real aspect: {
        var wh = page ? String(page.vars.size_var.value).split("x") : []
        return wh.length === 2 && Number(wh[1]) > 0 ? Number(wh[0]) / Number(wh[1]) : 16 / 9
    }
    spacing: Ui.s2

    Rectangle {
        id: screen
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(380, width / Math.max(0.5, root.aspect))
        radius: Ui.radius
        color: "#000000"
        border.color: Skin.c.line
        clip: true
        FrameView {
            anchors.fill: parent
            anchors.margins: 1
            preview: root.player
        }
        Column {
            anchors.centerIn: parent
            spacing: Ui.s2
            visible: root.player && root.player.message !== ""
            Icon { anchors.horizontalCenter: parent.horizontalCenter; name: "clapperboard"; size: 32; color: "#666666" }
            Text {
                width: Math.min(implicitWidth, screen.width - Ui.s5)
                text: root.player ? root.player.message : ""
                color: "#8A8A8A"
                font.pixelSize: Ui.text
                wrapMode: Text.Wrap
                horizontalAlignment: Text.AlignHCenter
            }
        }
        onWidthChanged: sizeTimer.restart()
        onHeightChanged: sizeTimer.restart()
        Timer {
            id: sizeTimer
            interval: 150
            onTriggered: if (root.player) root.player.setViewSize(Math.round(screen.width * Screen.devicePixelRatio),
                                                                  Math.round(screen.height * Screen.devicePixelRatio))
        }
        TapHandler { onDoubleTapped: root.player.toggle() }
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: Ui.s1
        Button {
            small: true; kind: "ghost"; iconName: "skip-back"
            onClicked: root.page.act("start")
            B.ToolTip.text: qsTr("hotkeys.action.tools.go_start")
            Accessible.name: qsTr("hotkeys.action.tools.go_start")
        }
        Button {
            small: true; kind: "ghost"; iconName: "chevron-left"
            onClicked: root.page.act("frame_back")
            B.ToolTip.text: root.tip("frame_back")
            Accessible.name: root.tip("frame_back")
        }
        Button {
            small: true
            kind: root.player && root.player.isPlaying ? "normal" : "primary"
            iconName: root.player && root.player.isPlaying ? "square" : "play"
            text: root.player && root.player.isPlaying ? qsTr("preview.stop_live") : qsTr("preview.play_live")
            onClicked: root.player.toggle()
            B.ToolTip.text: root.tip("play")
        }
        Button {
            small: true; kind: "ghost"; iconName: "chevron-right"
            onClicked: root.page.act("frame_forward")
            B.ToolTip.text: root.tip("frame_forward")
            Accessible.name: root.tip("frame_forward")
        }
        Text {
            Layout.leftMargin: Ui.s2
            text: root.tracks ? Tools.clock(root.tracks.time) + "  /  " + Tools.clock(root.tracks.length - 10) : ""
            color: Skin.c.accent
            font.family: Ui.mono
            font.pixelSize: Ui.textSmall
            font.weight: Font.DemiBold
        }
        Item { Layout.fillWidth: true }
        Button {
            small: true; kind: "ghost"; iconName: "camera"
            text: root.width > 520 ? qsTr("timeline.save_frame") : ""
            B.ToolTip.text: qsTr("timeline.save_frame_title")
            Accessible.name: qsTr("timeline.save_frame")
            onClicked: root.page.act("save_frame")
        }
    }
}
