import QtQuick
import QtQuick.Layouts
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
        nativeOn = true
        native.item.play(preview.url, preview.time)
        preview.setNativePlaying(true)
    }
    function stop() {
        if (nativeOn && native.item) {
            var at = native.item.stop()
            nativeOn = false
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
        visible: !root.nativeOn
    }
    // the file itself playing, with sound - when Qt's player can run here
    property bool nativeOn: false
    readonly property bool canPlayNative: GraphicsInfo.api !== GraphicsInfo.Software && native.status === Loader.Ready
    Loader {
        id: native
        anchors.fill: parent
        anchors.margins: 1
        visible: root.nativeOn
        active: root.preview !== null && GraphicsInfo.api !== GraphicsInfo.Software
        source: "NativePlayer.qml"
    }
    Connections {
        target: native.item
        ignoreUnknownSignals: true
        function onMoved(seconds) { if (root.preview) root.preview.nativeAt(seconds) }
        function onEnded() {
            if (root.nativeOn) { root.nativeOn = false; if (root.preview) root.preview.setNativePlaying(false) }
        }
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
