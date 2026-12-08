import QtQuick
import WbCore
import Wb

// The Waveform Editor's waveform (gui/pages/audio/waveform/view.py): the peaks,
// coloured where a region changes them, the selection, In and Out, the playhead
// and a time ruler.  Drag to select, click = In, Shift+click = Out, the wheel
// zooms, Shift+wheel scrolls.
Rectangle {
    id: root
    property var view: null
    property real hoverX: -1
    implicitHeight: 200
    radius: Ui.radius
    color: Skin.c.console
    border.color: area.containsMouse ? Skin.c.lineStrong : Skin.c.line
    clip: true

    readonly property int rulerH: 18
    function colourOf(action) {
        return action === "mute" ? Skin.c.bad : action === "boost" ? Skin.c.ok
             : action === "duck" ? Skin.c.warn : Skin.c.pink
    }

    Canvas {
        id: canvas
        anchors.fill: parent
        anchors.margins: 1
        antialiasing: true
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()

        function wavePath(ctx, cols, mid, amp) {
            ctx.beginPath()
            ctx.moveTo(0, mid)
            for (var x = 0; x < cols.length; ++x)
                ctx.lineTo(x + 0.5, mid - Math.max(0.5, cols[x] * amp))
            for (x = cols.length - 1; x >= 0; --x)
                ctx.lineTo(x + 0.5, mid + Math.max(0.5, cols[x] * amp))
            ctx.closePath()
        }

        onPaint: {
            var ctx = getContext("2d")
            var w = width, h = height
            ctx.reset()
            ctx.clearRect(0, 0, w, h)
            var v = root.view
            if (!v || !v.ready) return
            var waveH = h - root.rulerH
            var mid = waveH / 2
            var amp = mid - 6
            var cols = v.columns(Math.floor(w))
            var xin = v.xOf(v.markIn, w), xout = v.xOf(v.markOut, w)

            // the selection, under everything
            if (xout > xin) {
                ctx.fillStyle = Qt.alpha(Skin.c.accent, 0.14)
                ctx.fillRect(xin, 0, xout - xin, waveH)
            }
            // regions: a band, and the wave in their colour
            var spans = v.regionSpans
            for (var i = 0; i < spans.length; ++i) {
                var x0 = v.xOf(spans[i].start, w), x1 = v.xOf(spans[i].end, w)
                ctx.fillStyle = Qt.alpha(root.colourOf(spans[i].action), 0.12)
                ctx.fillRect(x0, 0, x1 - x0, waveH)
            }
            // the centre line and the wave
            ctx.strokeStyle = Qt.alpha(Skin.c.textDim, 0.35)
            ctx.lineWidth = 1
            ctx.beginPath(); ctx.moveTo(0, mid + 0.5); ctx.lineTo(w, mid + 0.5); ctx.stroke()
            var grad = ctx.createLinearGradient(0, 0, 0, waveH)
            grad.addColorStop(0, Qt.lighter(Skin.c.accent, 1.25))
            grad.addColorStop(0.5, Skin.c.accent)
            grad.addColorStop(1, Qt.lighter(Skin.c.accent, 1.25))
            wavePath(ctx, cols, mid, amp)
            ctx.fillStyle = grad
            ctx.fill()
            for (i = 0; i < spans.length; ++i) {
                x0 = v.xOf(spans[i].start, w); x1 = v.xOf(spans[i].end, w)
                ctx.save()
                ctx.beginPath(); ctx.rect(x0, 0, x1 - x0, waveH); ctx.clip()
                wavePath(ctx, cols, mid, amp)
                ctx.fillStyle = root.colourOf(spans[i].action)
                ctx.fill()
                ctx.restore()
            }
            // In and Out
            if (xout > xin) {
                ctx.strokeStyle = Skin.c.accent
                ctx.setLineDash([4, 3])
                ctx.beginPath(); ctx.moveTo(xin, 0.5); ctx.lineTo(xout, 0.5)
                ctx.moveTo(xin, waveH - 0.5); ctx.lineTo(xout, waveH - 0.5); ctx.stroke()
                ctx.setLineDash([])
            }
            marker(ctx, xin, waveH, Skin.c.ok, false)
            marker(ctx, xout, waveH, Skin.c.bad, true)
            // the playhead, while the selection is heard
            if (v.head >= 0) {
                var xh = v.xOf(v.head, w)
                ctx.strokeStyle = Skin.c.text
                ctx.lineWidth = 2
                ctx.beginPath(); ctx.moveTo(xh, 0); ctx.lineTo(xh, waveH); ctx.stroke()
                ctx.fillStyle = Skin.c.text
                ctx.beginPath(); ctx.moveTo(xh - 6, 0); ctx.lineTo(xh + 6, 0); ctx.lineTo(xh, 8); ctx.closePath(); ctx.fill()
            }
            // the ruler
            ctx.fillStyle = Qt.alpha(Skin.c.window, 0.6)
            ctx.fillRect(0, waveH, w, root.rulerH)
            ctx.strokeStyle = Qt.alpha(Skin.c.textDim, 0.6)
            ctx.lineWidth = 1
            ctx.font = "10px sans-serif"
            ctx.fillStyle = Skin.c.textDim
            var ticks = v.ruler(Math.floor(w))
            for (i = 0; i < ticks.length; ++i) {
                var tx = Math.round(ticks[i].x) + 0.5
                ctx.beginPath(); ctx.moveTo(tx, waveH); ctx.lineTo(tx, waveH + 5); ctx.stroke()
                ctx.textAlign = i === 0 ? "left" : i === ticks.length - 1 ? "right" : "center"
                ctx.fillText(ticks[i].text, Math.min(Math.max(tx, 2), w - 2), h - 4)
            }
        }
        function marker(ctx, x, waveH, colour, right) {
            ctx.strokeStyle = colour
            ctx.lineWidth = 2
            ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, waveH); ctx.stroke()
            ctx.fillStyle = colour
            ctx.beginPath()
            ctx.moveTo(x, 0); ctx.lineTo(right ? x - 9 : x + 9, 0); ctx.lineTo(x, 9)
            ctx.closePath(); ctx.fill()
        }
    }

    // what's under the pointer
    Rectangle {
        visible: root.hoverX >= 0 && root.view && root.view.ready
        x: root.hoverX
        width: 1
        height: parent.height - root.rulerH
        color: Qt.alpha(Skin.c.text, 0.35)
    }

    Column {
        anchors.centerIn: parent
        spacing: Ui.s2
        visible: root.view && !root.view.ready
        Icon { anchors.horizontalCenter: parent.horizontalCenter; name: "audio-waveform"; size: 32; color: Skin.c.textDim }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.view ? root.view.message : ""
            color: Skin.c.textDim
            font.pixelSize: Ui.text
        }
    }

    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.IBeamCursor
        property bool shifted: false
        onPressed: function(m) {
            shifted = (m.modifiers & Qt.ShiftModifier) !== 0
            if (shifted) root.view.shiftClick(m.x, width)
            else root.view.press(m.x, width)
        }
        onPositionChanged: function(m) {
            root.hoverX = m.x
            if (pressed && !shifted) root.view.drag(m.x, width)
        }
        onReleased: function(m) { if (!shifted) root.view.release(m.x, width) }
        onExited: root.hoverX = -1
        onWheel: function(wh) {
            var dir = (wh.angleDelta.y !== 0 ? wh.angleDelta.y : wh.angleDelta.x) > 0 ? 1 : -1
            root.view.wheel(wh.x, width, dir, (wh.modifiers & Qt.ShiftModifier) !== 0)
        }
    }

    Connections {
        target: root.view
        function onChanged() { canvas.requestPaint() }
    }
}
