import QtQuick
import WbCore

// Boxes over a video's picture (gui/kit/boxes.py): put it over a Preview, same
// size.  Boxes and the reports are in the video's pixels.
//   BoxOverlay {
//       anchors.fill: preview; videoWidth: page.videoW; videoHeight: page.videoH
//       boxes: page.boxes          // [{x, y, w, h, selected, label}]
//       onPressedAt: (x, y) => page.press(x, y)
//       onDraggedTo: (x, y) => page.dragTo(x, y)
//       onReleased: page.release()
//   }
Item {
    id: root
    property real videoWidth: 0
    property real videoHeight: 0
    property var boxes: []
    property color colour: Skin.c.accent
    property bool handles: true
    property real grabPx: 10            // how near counts as on an edge, on screen
    signal pressedAt(real x, real y)
    signal draggedTo(real x, real y)
    signal released()

    // where the picture sits (the preview fits it, keeping its shape)
    readonly property real scaleBy: videoWidth > 0 && videoHeight > 0
        ? Math.min(width / videoWidth, height / videoHeight) : 1
    readonly property real offX: (width - videoWidth * scaleBy) / 2
    readonly property real offY: (height - videoHeight * scaleBy) / 2
    readonly property real grab: grabPx / Math.max(0.0001, scaleBy)   // in video pixels
    function toVideo(px, py) { return Qt.point((px - offX) / scaleBy, (py - offY) / scaleBy) }

    // the part of a box a point is on (as core/boxedit.hit) - for the cursor
    function part(b, x, y) {
        var g = grab, x1 = b.x, y1 = b.y, x2 = b.x + b.w, y2 = b.y + b.h
        if (x < x1 - g || x > x2 + g || y < y1 - g || y > y2 + g) return ""
        var l = Math.abs(x - x1) <= g, r = Math.abs(x - x2) <= g
        var t = Math.abs(y - y1) <= g, bo = Math.abs(y - y2) <= g
        if (l && r) { l = Math.abs(x - x1) <= Math.abs(x - x2); r = !l }
        if (t && bo) { t = Math.abs(y - y1) <= Math.abs(y - y2); bo = !t }
        var v = t ? "t" : (bo ? "b" : ""), h = l ? "l" : (r ? "r" : "")
        return (v || h) ? v + h : "move"
    }
    function cursorFor(p) {
        if (p === "tl" || p === "br") return Qt.SizeFDiagCursor
        if (p === "tr" || p === "bl") return Qt.SizeBDiagCursor
        if (p === "t" || p === "b") return Qt.SizeVerCursor
        if (p === "l" || p === "r") return Qt.SizeHorCursor
        if (p === "move") return Qt.SizeAllCursor
        return Qt.CrossCursor
    }

    Repeater {
        model: root.boxes
        delegate: Item {
            id: box
            required property var modelData
            x: root.offX + modelData.x * root.scaleBy
            y: root.offY + modelData.y * root.scaleBy
            width: modelData.w * root.scaleBy
            height: modelData.h * root.scaleBy
            readonly property bool chosen: modelData.selected === undefined || modelData.selected
            Rectangle {
                anchors.fill: parent
                color: Qt.rgba(root.colour.r, root.colour.g, root.colour.b, box.chosen ? 0.12 : 0.06)
                border.width: box.chosen ? 2 : 1
                border.color: box.chosen ? root.colour : Qt.rgba(1, 1, 1, 0.7)
            }
            Rectangle {
                visible: !!box.modelData.label
                x: 0; y: -height - 2
                width: tag.implicitWidth + 10; height: 18; radius: 4
                color: box.chosen ? root.colour : "#B0000000"
                Text { id: tag; anchors.centerIn: parent; text: box.modelData.label || ""; color: "white"; font.pixelSize: 11 }
            }
            // the eight handles
            Repeater {
                model: root.handles && box.chosen ? [[0, 0], [0.5, 0], [1, 0], [1, 0.5], [1, 1], [0.5, 1], [0, 1], [0, 0.5]] : []
                delegate: Rectangle {
                    required property var modelData
                    width: 10; height: 10; radius: 2
                    x: modelData[0] * box.width - 5
                    y: modelData[1] * box.height - 5
                    color: root.colour
                    border.color: "white"
                }
            }
        }
    }
    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton
        onPressed: function(m) { var p = root.toVideo(m.x, m.y); root.pressedAt(p.x, p.y) }
        onPositionChanged: function(m) {
            var p = root.toVideo(m.x, m.y)
            if (pressed) { root.draggedTo(p.x, p.y); return }
            var shape = Qt.CrossCursor
            for (var i = root.boxes.length - 1; i >= 0; --i) {
                var k = root.part(root.boxes[i], p.x, p.y)
                if (k !== "") { shape = root.cursorFor(k); break }
            }
            cursorShape = shape
        }
        onReleased: root.released()
    }
}
