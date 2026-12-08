import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// The result's picture (a Compare's "after" side) where a click or a drag puts
// something: placed(fx, fy) with fx, fy the spot's share (0..1) of the video's
// width and height.  Under it: play, and a slider through the video.
//   PlacePreview { compare: page.parts.compare; videoWidth: ...; onPlaced: (x, y) => page.placeAt(x, y) }
ColumnLayout {
    id: root
    property var compare: null
    property real videoWidth: 0
    property real videoHeight: 0
    property string label: ""
    property string hint: ""
    property int viewHeight: 320
    signal placed(real fx, real fy)
    Layout.fillWidth: true
    spacing: Ui.s2

    Preview {
        id: view
        Layout.fillWidth: true
        Layout.preferredHeight: root.viewHeight
        preview: root.compare ? root.compare.after : null
        controls: false
        Tag { anchors.right: parent.right; anchors.top: parent.top; anchors.margins: Ui.s2; text: root.label; accent: true; visible: root.label !== "" }
        Tag {
            anchors.left: parent.left; anchors.bottom: parent.bottom; anchors.margins: Ui.s2
            text: root.hint
            visible: root.hint !== "" && root.videoWidth > 0
        }
        MouseArea {
            anchors.fill: parent
            enabled: root.videoWidth > 0 && root.videoHeight > 0
            cursorShape: enabled ? Qt.CrossCursor : Qt.ArrowCursor
            readonly property real k: Math.min(width / Math.max(1, root.videoWidth), height / Math.max(1, root.videoHeight))
            readonly property real ox: (width - root.videoWidth * k) / 2
            readonly property real oy: (height - root.videoHeight * k) / 2
            function report(m) {
                var fx = (m.x - ox) / Math.max(1, root.videoWidth * k)
                var fy = (m.y - oy) / Math.max(1, root.videoHeight * k)
                root.placed(Math.max(0, Math.min(1, fx)), Math.max(0, Math.min(1, fy)))
            }
            onPressed: function(m) { report(m) }
            onPositionChanged: function(m) { if (pressed) report(m) }
        }
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: Ui.s2
        Button {
            iconName: root.compare && root.compare.isPlaying ? "square" : "play"
            text: root.compare && root.compare.isPlaying ? qsTr("preview.stop_live") : qsTr("preview.play_live")
            enabled: root.compare && root.compare.length > 0
            onClicked: root.compare.toggle_play()
        }
        B.Slider {
            id: pos
            Layout.fillWidth: true
            from: 0
            to: root.compare ? Math.max(0.01, root.compare.length) : 1
            value: root.compare ? root.compare.at : 0
            enabled: root.compare && root.compare.length > 0
            onMoved: root.compare.seek(value)
            background: Rectangle {
                x: pos.leftPadding; y: pos.topPadding + pos.availableHeight / 2 - 2
                width: pos.availableWidth; height: 4; radius: 2; color: Skin.c.line
                Rectangle { width: pos.visualPosition * parent.width; height: 4; radius: 2; color: Skin.c.accent }
            }
            handle: Rectangle {
                x: pos.leftPadding + pos.visualPosition * (pos.availableWidth - width)
                y: pos.topPadding + pos.availableHeight / 2 - 7
                width: 14; height: 14; radius: 7; color: Skin.c.text
            }
        }
        Text {
            text: root.compare ? Tools.clock(root.compare.at) : ""
            color: Skin.c.textDim
            font.family: Ui.mono
            font.pixelSize: Ui.textSmall
        }
    }
}
