import QtQuick
import QtQuick.Layouts
import QtMultimedia
import WbCore

// A video's picture (gui.kit.preview.Preview): frames FFmpeg makes, or the file
// playing with sound.  Space plays and pauses when it has focus.
//   Preview { preview: page.parts.preview; Layout.fillWidth: true; Layout.preferredHeight: 360 }
Rectangle {
    id: root
    property var preview: null
    property bool controls: true
    readonly property bool playing: preview ? preview.isPlaying : false
    implicitWidth: 640
    implicitHeight: 360
    radius: Ui.radius
    color: "#000000"
    border.color: Skin.c.line
    clip: true

    function togglePlay() {
        if (!preview || preview.source === "") return
        if (playing) { stop(); return }
        if (preview.filtered || !canPlayNative) { preview.play(); return }
        player.source = preview.url
        player.position = Math.round(preview.time * 1000)
        player.play()
        preview.setNativePlaying(true)
    }
    function stop() {
        if (player.playbackState !== MediaPlayer.StoppedState) {
            var at = player.position / 1000
            player.stop()
            preview.setNativePlaying(false)
            preview.show(at)
        } else if (preview) {
            preview.stop()
        }
    }

    // FFmpeg's frames (stills, and playing through a filter)
    FrameView {
        anchors.fill: parent
        anchors.margins: 1
        preview: root.preview
        visible: !root.nativePlaying
    }
    // the file itself playing, with sound (Qt's player; needs a graphics card)
    VideoOutput {
        id: out
        anchors.fill: parent
        anchors.margins: 1
        fillMode: VideoOutput.PreserveAspectFit
        visible: root.nativePlaying
    }
    readonly property bool nativePlaying: player.playbackState !== MediaPlayer.StoppedState
    readonly property bool canPlayNative: GraphicsInfo.api !== GraphicsInfo.Software
    onWidthChanged: sizeTimer.restart()
    onHeightChanged: sizeTimer.restart()
    Timer {
        id: sizeTimer
        interval: 150
        onTriggered: if (root.preview) root.preview.setViewSize(Math.round(root.width * Screen.devicePixelRatio),
                                                                Math.round(root.height * Screen.devicePixelRatio))
    }
    MediaPlayer {
        id: player
        videoOutput: out
        audioOutput: AudioOutput {}
        onPositionChanged: if (playbackState === MediaPlayer.PlayingState && root.preview) root.preview.nativeAt(position / 1000)
        onPlaybackStateChanged: if (playbackState === MediaPlayer.StoppedState && root.preview && root.preview.isPlaying && !root.preview.filtered) root.preview.setNativePlaying(false)
    }

    // what's going on when there's no picture
    Column {
        anchors.centerIn: parent
        spacing: Ui.s2
        visible: root.preview && root.preview.message !== ""
        Icon {
            anchors.horizontalCenter: parent.horizontalCenter
            name: root.preview && root.preview.source === "" ? "film" : "loader"
            size: 32
            color: "#666666"
            RotationAnimation on rotation {
                running: root.preview && root.preview.source !== "" && root.preview.message !== "" && root.visible
                from: 0; to: 360; duration: 1400; loops: Animation.Infinite
            }
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.preview ? root.preview.message : ""
            color: "#8A8A8A"
            font.pixelSize: Ui.text
        }
    }

    // play / pause, and the time, over the picture's bottom
    Rectangle {
        visible: root.controls && root.preview && root.preview.source !== ""
        anchors.left: parent.left
        anchors.bottom: parent.bottom
        anchors.margins: Ui.s2
        height: 32
        width: bar.implicitWidth + Ui.s3
        radius: 16
        color: "#B0000000"
        opacity: hover.hovered || root.playing ? 1 : 0.7
        Behavior on opacity { NumberAnimation { duration: Ui.quick } }
        RowLayout {
            id: bar
            anchors.verticalCenter: parent.verticalCenter
            x: 4
            spacing: Ui.s1
            Button {
                kind: "ghost"; small: true
                iconName: root.playing ? "pause" : "play"
                onClicked: root.togglePlay()
                Accessible.name: root.playing ? qsTr("btn.pause") : qsTr("btn.play")
            }
            Text {
                text: root.preview ? Tools.clock(root.preview.time) + (root.preview.length > 0 ? "  /  " + Tools.clock(root.preview.length) : "") : ""
                color: "#E0E0E0"
                font.family: Ui.mono
                font.pixelSize: Ui.textSmall
            }
        }
    }
    HoverHandler { id: hover }
    TapHandler { onDoubleTapped: root.togglePlay() }
    Keys.onSpacePressed: togglePlay()
}
