import QtQuick
import WbCore
import Wb

// The Speed Ramper's curve: speed (a doubling scale) against the source's time.
//   SpeedCurve { graph: page.graph }   ({line, marks, refs}, every position 0..1)
Rectangle {
    id: root
    property var graph: ({})
    implicitHeight: 150
    radius: Ui.radiusSmall
    color: Skin.c.console
    border.color: Skin.c.line
    onGraphChanged: canvas.requestPaint()

    Canvas {
        id: canvas
        anchors.fill: parent
        anchors.margins: 8
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        readonly property real pad: 34
        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            var g = root.graph
            if (!g || !g.line) return
            var w = width - pad, h = height
            function X(f) { return pad + f * w }
            function Y(f) { return f * h }
            ctx.font = "10px " + Ui.mono
            ctx.textBaseline = "middle"
            for (var i = 0; i < g.refs.length; ++i) {
                var ref = g.refs[i]
                ctx.strokeStyle = ref[0] === "1×" ? Skin.c.lineStrong : Skin.c.line
                ctx.lineWidth = 1
                ctx.setLineDash(ref[0] === "1×" ? [] : [2, 3])
                ctx.beginPath(); ctx.moveTo(pad, Y(ref[1])); ctx.lineTo(width, Y(ref[1])); ctx.stroke()
                ctx.fillStyle = Skin.c.textDim
                ctx.fillText(ref[0], 0, Y(ref[1]))
            }
            ctx.setLineDash([])
            ctx.strokeStyle = Skin.c.accent
            ctx.lineWidth = 2
            ctx.beginPath()
            for (var j = 0; j < g.line.length; ++j) {
                var p = g.line[j]
                if (j === 0) ctx.moveTo(X(p[0]), Y(p[1])); else ctx.lineTo(X(p[0]), Y(p[1]))
            }
            ctx.stroke()
            ctx.fillStyle = Skin.c.accent
            for (var k = 0; k < g.marks.length; ++k) {
                var m = g.marks[k]
                ctx.beginPath(); ctx.arc(X(m[0]), Y(m[1]), 4, 0, Math.PI * 2); ctx.fill()
            }
        }
    }
}
