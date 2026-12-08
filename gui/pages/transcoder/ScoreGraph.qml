import QtQuick
import WbCore
import Wb

// The score frame by frame over the video (page.graph); a click shows that moment.
Rectangle {
    id: root
    property var graph: ({})
    signal picked(real seconds)
    readonly property bool hasData: graph && graph.times !== undefined && graph.times.length > 1
    readonly property int padL: 34
    readonly property int padR: 8
    readonly property int padY: 8
    implicitHeight: 150
    radius: Ui.radiusSmall
    color: Skin.c.console
    border.color: Skin.c.line
    onGraphChanged: canvas.requestPaint()
    onWidthChanged: canvas.requestPaint()

    function xOf(t) { return padL + (t - graph.t0) / Math.max(1e-6, graph.t1 - graph.t0) * (width - padL - padR) }
    function yOf(v) { return padY + (graph.hi - Math.min(graph.hi, Math.max(graph.lo, v))) / (graph.hi - graph.lo) * (height - 2 * padY) }

    Canvas {
        id: canvas
        anchors.fill: parent
        onPaint: {
            var c = getContext("2d")
            c.reset()
            if (!root.hasData) return
            var g = root.graph
            c.strokeStyle = Skin.c.line
            c.fillStyle = Skin.c.textDim
            c.font = "11px sans-serif"
            c.textAlign = "right"
            c.textBaseline = "middle"
            c.setLineDash([2, 3])
            var last = -100
            for (var i = 0; i < g.guides.length; ++i) {
                var y = root.yOf(g.guides[i])
                c.beginPath(); c.moveTo(root.padL, y); c.lineTo(width - root.padR, y); c.stroke()
                if (y - last >= 11) { c.fillText(String(g.guides[i]), root.padL - 4, y); last = y }
            }
            c.setLineDash([])
            c.strokeStyle = Skin.c.accent
            c.lineWidth = 1.5
            c.beginPath()
            for (var k = 0; k < g.times.length; ++k) {
                var x = root.xOf(g.times[k]), yy = root.yOf(g.values[k])
                if (k === 0) c.moveTo(x, yy); else c.lineTo(x, yy)
            }
            c.stroke()
        }
    }
    Text {
        visible: root.hasData
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: root.padY
        text: root.hasData ? root.graph.name + " per frame - click to look" : ""
        color: Skin.c.textDim
        font.pixelSize: Ui.textSmall
    }
    Hint {
        anchors.centerIn: parent
        visible: !root.hasData
        text: qsTr("compare.the_score_over_time_appears_here")
    }
    MouseArea {
        anchors.fill: parent
        enabled: root.hasData
        cursorShape: Qt.PointingHandCursor
        onClicked: function(e) {
            var f = (e.x - root.padL) / Math.max(1, root.width - root.padL - root.padR)
            root.picked(root.graph.t0 + Math.max(0, Math.min(1, f)) * (root.graph.t1 - root.graph.t0))
        }
    }
}
