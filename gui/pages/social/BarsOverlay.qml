import QtQuick
import WbCore

// Over a Preview (same size): everything outside the box kept is shaded and
// marked as going, the box itself outlined.  keep: {x, y, w, h, vw, vh} in the
// video's pixels ({} draws nothing).
Item {
    id: root
    property var keep: ({})
    property string removedText: ""
    property color barColour: Skin.c.bad
    readonly property bool shown: keep && keep.vw > 0 && keep.vh > 0
    readonly property real scaleBy: shown ? Math.min(width / keep.vw, height / keep.vh) : 1
    readonly property real ix: shown ? (width - keep.vw * scaleBy) / 2 : 0
    readonly property real iy: shown ? (height - keep.vh * scaleBy) / 2 : 0
    readonly property real kx0: shown ? ix + keep.x * scaleBy : 0
    readonly property real ky0: shown ? iy + keep.y * scaleBy : 0
    readonly property real kx1: shown ? ix + (keep.x + keep.w) * scaleBy : 0
    readonly property real ky1: shown ? iy + (keep.y + keep.h) * scaleBy : 0
    readonly property real iw: shown ? keep.vw * scaleBy : 0
    readonly property real ih: shown ? keep.vh * scaleBy : 0
    visible: shown

    Repeater {
        // above, below, left, right of what's kept
        model: root.shown ? [
            [root.ix, root.iy, root.iw, root.ky0 - root.iy],
            [root.ix, root.ky1, root.iw, root.iy + root.ih - root.ky1],
            [root.ix, root.ky0, root.kx0 - root.ix, root.ky1 - root.ky0],
            [root.kx1, root.ky0, root.ix + root.iw - root.kx1, root.ky1 - root.ky0]
        ] : []
        delegate: Rectangle {
            required property var modelData
            x: modelData[0]; y: modelData[1]
            width: Math.max(0, modelData[2]); height: Math.max(0, modelData[3])
            visible: width >= 2 && height >= 2
            color: Qt.rgba(root.barColour.r, root.barColour.g, root.barColour.b, 0.45)
            Text {
                anchors.centerIn: parent
                visible: parent.height >= 16 && parent.width >= 90
                text: root.removedText
                color: "white"
                font.pixelSize: 11
                font.weight: Font.Bold
            }
        }
    }
    Rectangle {
        x: root.kx0; y: root.ky0
        width: root.kx1 - root.kx0; height: root.ky1 - root.ky0
        color: "transparent"
        border.width: 2
        border.color: Skin.c.accent
    }
}
