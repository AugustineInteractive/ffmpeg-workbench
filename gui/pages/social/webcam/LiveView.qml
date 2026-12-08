import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// The studio's live picture (gui/pages/social/webcam/live.py LiveFeed), with a
// line round the chosen layer, the framing grid and the teleprompter drawn over
// it (never recorded).  A click chooses the layer in front there.
Rectangle {
    id: root
    property var page: null
    readonly property var feed: page ? page.parts.live : null
    readonly property var over: page ? page.parts.overlays : null
    color: "#000000"
    radius: Ui.radius
    border.color: Skin.c.line
    clip: true
    implicitWidth: 640
    implicitHeight: 360

    // where the picture is drawn (fitted, centred)
    readonly property real k: Math.min(width / Math.max(0.01, feed ? feed.aspect : 16 / 9), height)
    readonly property real picW: k * (feed ? feed.aspect : 16 / 9)
    readonly property real picH: k
    readonly property real picX: (width - picW) / 2
    readonly property real picY: (height - picH) / 2

    onWidthChanged: sizeTimer.restart()
    onHeightChanged: sizeTimer.restart()
    Timer {
        id: sizeTimer
        interval: 200
        onTriggered: if (root.feed) root.feed.setViewSize(Math.round(root.width * Screen.devicePixelRatio),
                                                          Math.round(root.height * Screen.devicePixelRatio))
    }
    Component.onCompleted: sizeTimer.start()

    property bool any: false
    Connections { target: root.feed; function onFrameShown() { root.any = true } }
    FrameView {
        anchors.fill: parent
        anchors.margins: 1
        preview: root.feed
    }
    Text {
        anchors.centerIn: parent
        visible: !root.any
        color: "#888888"
        font.pixelSize: Ui.text
        text: qsTr("webcam.starting")
    }

    // the chosen layer's outline
    Rectangle {
        readonly property var box: root.feed ? root.feed.outline : []
        visible: box.length === 4 && root.any
        x: root.picX + Math.max(0, box[0] || 0) * root.picW
        y: root.picY + Math.max(0, box[1] || 0) * root.picH
        width: (Math.min(1, box[2] || 0) - Math.max(0, box[0] || 0)) * root.picW
        height: (Math.min(1, box[3] || 0) - Math.max(0, box[1] || 0)) * root.picH
        color: "transparent"
        border.color: "#000000"
        border.width: 4
        Rectangle { anchors.fill: parent; anchors.margins: 1; color: "transparent"; border.color: Skin.c.accent; border.width: 2 }
    }

    // the framing grid (thirds)
    Item {
        anchors.fill: parent
        visible: root.over && root.over.vars.grid_on.value
        Repeater {
            model: [1, 2]
            delegate: Item {
                required property int modelData
                anchors.fill: parent
                Rectangle { x: root.width * modelData / 3; width: 1; height: root.height; color: "#B0FFFFFF" }
                Rectangle { y: root.height * modelData / 3; height: 1; width: root.width; color: "#B0FFFFFF" }
            }
        }
    }

    // the teleprompter: the script scrolls up over the top of the picture
    Item {
        id: prompter
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        height: parent.height * 0.4
        clip: true
        readonly property string script: root.over ? String(root.over.vars.prompter_text.value).trim() : ""
        visible: root.over && root.over.vars.prompter_on.value && script !== ""
        Rectangle { anchors.fill: parent; color: "#80000000" }
        Text {
            id: scroller
            x: 20
            width: parent.width - 40
            y: parent.height
            text: prompter.script
            color: "#FFFFFF"
            wrapMode: Text.Wrap
            horizontalAlignment: Text.AlignHCenter
            font.pixelSize: 22
            font.weight: Font.Bold
        }
        Timer {
            interval: 33
            repeat: true
            running: prompter.visible
            onTriggered: {
                scroller.y -= Number(root.over.vars.prompter_speed.value)
                if (scroller.y < -scroller.height) scroller.y = prompter.height
            }
        }
    }

    // a photo's flash
    Rectangle {
        id: flashRect
        anchors.fill: parent
        color: "#FFFFFF"
        opacity: 0
        NumberAnimation { id: flashAnim; target: flashRect; property: "opacity"; from: 1; to: 0; duration: 350 }
    }
    Connections { target: root.page; function onFlash() { flashAnim.restart() } }

    TapHandler {
        onTapped: function(point) { root.page.previewClicked(point.position.x, point.position.y, root.width, root.height) }
    }
}
