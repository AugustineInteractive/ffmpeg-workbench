import QtQuick
import WbCore
import Wb

// Beat Sync Cutter's strip: the music's energy, a line at each beat (bright where
// a cut falls), and the part of the song left out dimmed.
//   BeatStrip { strip: page.strip }     // {bars: [0..1], beats: [{at, cut}], from, to}
Rectangle {
    id: root
    property var strip: ({ bars: [], beats: [], from: 0, to: 1 })
    readonly property color barColour: Skin.c.accentSoft
    readonly property color cutColour: Skin.c.accent
    readonly property color beatColour: Skin.c.lineStrong
    implicitHeight: 72
    radius: Ui.radiusSmall
    color: Skin.c.console
    border.color: Skin.c.line
    onStripChanged: canvas.requestPaint()
    onWidthChanged: canvas.requestPaint()

    Canvas {
        id: canvas
        anchors.fill: parent
        anchors.margins: 1
        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            var s = root.strip, w = width, h = height
            if (!s) return
            var bars = s.bars || []
            ctx.fillStyle = root.barColour
            for (var i = 0; i < bars.length; ++i) {
                var x = i / bars.length * w, bw = Math.max(1, w / bars.length)
                var v = bars[i] * (h - 4)
                ctx.fillRect(x, h - v, bw, v)
            }
            var beats = s.beats || []
            for (var j = 0; j < beats.length; ++j) {
                ctx.fillStyle = beats[j].cut ? root.cutColour : root.beatColour
                ctx.fillRect(Math.round(beats[j].at * w), 0, 1, h)
            }
            ctx.fillStyle = "rgba(0,0,0,0.55)"
            if (s.from > 0) ctx.fillRect(0, 0, s.from * w, h)
            if (s.to < 1) ctx.fillRect(s.to * w, 0, w - s.to * w, h)
        }
    }
}
