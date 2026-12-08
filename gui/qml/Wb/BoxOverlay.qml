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
// A box may also say how it looks and behaves (all optional):
//   tone: "accent" | "warn" | "dim" | "white"   oval: true     strong: true (filled)
//   faint: true (a thin, see-through outline)   edges: false (only its inside grabs)
//   hand: true (a pointing hand over it: a click chooses it)   tip: "Click to blur"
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
    signal hoveredAt(real x, real y)    // the pointer over the picture (no button down)
    signal exited()
    signal deletePressed()               // Delete or Backspace while the picture has focus

    // where the picture sits (the preview fits it, keeping its shape)
    readonly property real scaleBy: videoWidth > 0 && videoHeight > 0
        ? Math.min(width / videoWidth, height / videoHeight) : 1
    readonly property real offX: (width - videoWidth * scaleBy) / 2
    readonly property real offY: (height - videoHeight * scaleBy) / 2
    readonly property real grab: grabPx / Math.max(0.0001, scaleBy)   // in video pixels
    function toVideo(px, py) { return Qt.point((px - offX) / scaleBy, (py - offY) / scaleBy) }
    function toneColour(b) {
        if (b.tone === "warn") return Skin.c.warn
        if (b.tone === "dim") return Qt.rgba(1, 1, 1, 0.55)
        if (b.tone === "white") return "white"
        return root.colour
    }

    // the part of a box a point is on (as core/boxedit.hit) - for the cursor
    function part(b, x, y) {
        var g = b.edges === false ? 0 : grab, x1 = b.x, y1 = b.y, x2 = b.x + b.w, y2 = b.y + b.h
        if (x < x1 - g || x > x2 + g || y < y1 - g || y > y2 + g) return ""
        if (b.edges === false) return b.hand ? "hand" : "move"
        var l = Math.abs(x - x1) <= g, r = Math.abs(x - x2) <= g
        var t = Math.abs(y - y1) <= g, bo = Math.abs(y - y2) <= g
        if (l && r) { l = Math.abs(x - x1) <= Math.abs(x - x2); r = !l }
        if (t && bo) { t = Math.abs(y - y1) <= Math.abs(y - y2); bo = !t }
        var v = t ? "t" : (bo ? "b" : ""), h = l ? "l" : (r ? "r" : "")
        return (v || h) ? v + h : (b.hand ? "hand" : "move")
    }
    function cursorFor(p) {
        if (p === "tl" || p === "br") return Qt.SizeFDiagCursor
        if (p === "tr" || p === "bl") return Qt.SizeBDiagCursor
        if (p === "t" || p === "b") return Qt.SizeVerCursor
        if (p === "l" || p === "r") return Qt.SizeHorCursor
        if (p === "move") return Qt.SizeAllCursor
        if (p === "hand") return Qt.PointingHandCursor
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
            readonly property color tint: root.toneColour(modelData)
            readonly property bool faint: !!modelData.faint
            // the outline: a rectangle, or an ellipse (a circle stretched to the box)
            Rectangle {
                id: outline
                readonly property real side: Math.max(1, Math.min(box.width, box.height))
                width: box.modelData.oval ? side : box.width
                height: box.modelData.oval ? side : box.height
                radius: box.modelData.oval ? side / 2 : 0
                antialiasing: true
                color: Qt.rgba(box.tint.r, box.tint.g, box.tint.b,
                               box.modelData.strong ? 0.35 : (box.chosen ? 0.12 : 0.05))
                border.width: box.faint ? 1 : (box.chosen ? 2 : 1)
                border.color: box.faint ? Qt.rgba(box.tint.r, box.tint.g, box.tint.b, 0.6) : box.tint
                transform: Scale {
                    xScale: box.modelData.oval ? box.width / outline.side : 1
                    yScale: box.modelData.oval ? box.height / outline.side : 1
                }
            }
            Rectangle {
                visible: !!box.modelData.label
                x: 0; y: box.y - root.offY < 20 ? 2 : -height - 2
                width: tag.implicitWidth + 10; height: 18; radius: 4
                color: box.chosen && !box.faint ? box.tint : "#B0000000"
                Text {
                    id: tag
                    anchors.centerIn: parent
                    text: box.modelData.label || ""
                    color: box.chosen && !box.faint && box.modelData.tone === "white" ? "black" : "white"
                    font.pixelSize: 11
                    font.weight: Font.DemiBold
                }
            }
            // what a click does, under the box (or over it at the bottom of the picture)
            Rectangle {
                visible: !!box.modelData.tip
                x: 0
                y: box.y + box.height + 26 > root.height ? -height - 22 : box.height + 4
                width: tipText.implicitWidth + 12; height: 22; radius: 4
                color: "#E0000000"
                Text { id: tipText; anchors.centerIn: parent; text: box.modelData.tip || ""; color: "white"; font.pixelSize: 12; font.weight: Font.DemiBold }
            }
            // the eight handles
            Repeater {
                model: root.handles && box.chosen && box.modelData.edges !== false && !box.faint
                       ? [[0, 0], [0.5, 0], [1, 0], [1, 0.5], [1, 1], [0.5, 1], [0, 1], [0, 0.5]] : []
                delegate: Rectangle {
                    required property var modelData
                    width: 10; height: 10; radius: 2
                    x: modelData[0] * box.width - 5
                    y: modelData[1] * box.height - 5
                    color: box.tint
                    border.color: "white"
                }
            }
        }
    }
    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton
        preventStealing: true           // a drag on the picture never scrolls the page
        cursorShape: Qt.CrossCursor
        onPressed: function(m) {
            root.forceActiveFocus()
            var p = root.toVideo(m.x, m.y)
            root.pressedAt(p.x, p.y)
        }
        onPositionChanged: function(m) {
            var p = root.toVideo(m.x, m.y)
            if (pressed) { root.draggedTo(p.x, p.y); return }
            root.hoveredAt(p.x, p.y)
            root._cursorAt(p)
        }
        onReleased: { root.released(); root._cursorAt(root.toVideo(mouseX, mouseY)) }
        onExited: root.exited()
    }
    function _cursorAt(p) {
        var shape = Qt.CrossCursor
        for (var i = root.boxes.length - 1; i >= 0; --i) {
            var k = root.part(root.boxes[i], p.x, p.y)
            if (k !== "") { shape = root.cursorFor(k); break }
        }
        mouse.cursorShape = shape
    }
    activeFocusOnTab: true
    Keys.onDeletePressed: root.deletePressed()
    Keys.onPressed: function(e) { if (e.key === Qt.Key_Backspace) { root.deletePressed(); e.accepted = true } }
}
