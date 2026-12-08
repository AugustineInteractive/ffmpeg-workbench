import QtQuick
import WbCore

// A thin progress bar: value 0..1, or busy (moving) when the length is unknown.
Rectangle {
    id: root
    property real value: 0
    property bool busy: false
    implicitHeight: 6
    implicitWidth: 200
    radius: height / 2
    color: Skin.c.line
    clip: true
    Rectangle {
        visible: !root.busy
        width: Math.max(0, Math.min(1, root.value)) * parent.width
        height: parent.height
        radius: parent.radius
        color: Skin.c.accent
        Behavior on width { NumberAnimation { duration: Ui.smooth } }
    }
    Rectangle {
        id: runner
        visible: root.busy
        width: parent.width * 0.3
        height: parent.height
        radius: parent.radius
        color: Skin.c.accent
        NumberAnimation on x {
            running: root.busy && root.visible
            from: -runner.width; to: root.width
            duration: 1200; loops: Animation.Infinite
        }
    }
}
