import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import WbTimeline

// The tracks (gui/pages/timeline/tracks.py): a header per track on the left
// (hide / mute it), the time ruler on top (press or drag it to move the
// playhead), the clips below at `zoom` pixels a second.  Drag a clip to move
// it (to another track of its kind too) or an end to trim it; edges snap.
// Ctrl + wheel zooms around the pointer, the wheel scrolls (Shift: sideways).
// Time runs left to right in every language.
Rectangle {
    id: root
    function tip(name) { return page ? page.tip(name) : "" }
    property var page: null
    property var tracks: page ? page.parts.canvas : null
    property bool following: false     // keep the playhead in view (while it plays)
    readonly property real zoom: tracks ? tracks.zoomValue : 60
    readonly property var rows: tracks ? tracks.rows : []
    readonly property int rulerH: 28
    readonly property int trackH: 56
    readonly property int headerW: 176
    readonly property real playX: (tracks ? tracks.time : 0) * zoom

    LayoutMirroring.enabled: false
    LayoutMirroring.childrenInherit: true
    implicitWidth: 600
    implicitHeight: rulerH + Math.max(1, rows.length) * trackH + 16
    radius: Ui.radius
    color: Skin.c.console
    border.color: Skin.c.line
    clip: true

    function kindColour(kind) {
        return kind === "video" ? Skin.c.accent : kind === "image" ? Skin.c.pink
             : kind === "audio" ? Skin.c.ok : Skin.c.warn
    }
    function trackIcon(kind) {
        return kind === "main" ? "film" : kind === "overlay" ? "layers" : kind === "text" ? "type" : "music"
    }
    function stamp(t, step) {
        var m = Math.floor(t / 60), s = Math.floor(t % 60)
        var out = m + ":" + (s < 10 ? "0" : "") + s
        return step < 1 ? out + "." + Math.floor((t % 1) * 10 + 0.001) : out
    }
    function scrollTo(x) {
        flick.contentX = Math.max(0, Math.min(flick.contentWidth - flick.width, x))
    }
    // the playhead stays in view while it plays
    onPlayXChanged: {
        if (!following) return
        if (playX > flick.contentX + flick.width - 40 || playX < flick.contentX)
            scrollTo(playX - 40)
    }

    // ── the corner: zoom ────────────────────────────────────────────────────
    Rectangle {
        id: corner
        width: root.headerW; height: root.rulerH
        color: Skin.c.card
        radius: Ui.radius
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Skin.c.line }
        Row {
            anchors.centerIn: parent
            spacing: 2
            Button {
                kind: "ghost"; small: true; iconName: "zoom-out"; implicitHeight: 24
                onClicked: root.tracks.zoomBy(1 / 1.4)
                B.ToolTip.text: root.tip("zoom_out")
                Accessible.name: root.tip("zoom_out")
            }
            Button {
                kind: "ghost"; small: true; iconName: "move-horizontal"; implicitHeight: 24
                onClicked: root.page.act("zoom_fit")
                B.ToolTip.text: root.tip("zoom_fit")
                Accessible.name: root.tip("zoom_fit")
            }
            Button {
                kind: "ghost"; small: true; iconName: "zoom-in"; implicitHeight: 24
                onClicked: root.tracks.zoomBy(1.4)
                B.ToolTip.text: root.tip("zoom_in")
                Accessible.name: root.tip("zoom_in")
            }
        }
    }

    // ── the ruler ───────────────────────────────────────────────────────────
    Item {
        id: ruler
        x: root.headerW; width: flick.width; height: root.rulerH
        clip: true
        readonly property real step: {
            var steps = [0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600]
            for (var i = 0; i < steps.length; ++i) if (steps[i] * root.zoom >= 70) return steps[i]
            return 600
        }
        readonly property int first: Math.floor(flick.contentX / root.zoom / step)
        Rectangle { anchors.fill: parent; color: Skin.c.card }
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Skin.c.line }
        Repeater {
            model: Math.ceil(flick.width / root.zoom / ruler.step) + 2
            delegate: Item {
                required property int index
                readonly property real at: (ruler.first + index) * ruler.step
                x: at * root.zoom - flick.contentX
                height: ruler.height
                Rectangle { y: parent.height - 8; width: 1; height: 8; color: Skin.c.lineStrong }
                Text {
                    x: 3; y: 3
                    text: root.stamp(parent.at, ruler.step)
                    color: Skin.c.textDim
                    font.pixelSize: 10
                    font.family: Ui.mono
                }
            }
        }
        // the playhead's handle
        Rectangle {
            x: root.playX - flick.contentX - width / 2
            y: root.rulerH - height - 2
            width: 12; height: 12; radius: 3
            rotation: 45
            color: Skin.c.bad
        }
        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.SizeHorCursor
            onPressed: function(m) { root.forceActiveFocus(); root.tracks.scrub(m.x + flick.contentX) }
            onPositionChanged: function(m) { if (pressed) root.tracks.scrub(Math.max(0, m.x + flick.contentX)) }
        }
    }

    // ── a header per track ──────────────────────────────────────────────────
    Item {
        y: root.rulerH; width: root.headerW; height: flick.height
        clip: true
        Column {
            y: -flick.contentY
            Repeater {
                model: root.rows
                delegate: Rectangle {
                    required property var modelData
                    required property int index
                    width: root.headerW; height: root.trackH
                    color: Skin.c.card
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Skin.c.line }
                    Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: Skin.c.line }
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: Ui.s2
                        anchors.rightMargin: Ui.s1
                        spacing: Ui.s2
                        Icon { name: root.trackIcon(modelData.kind); size: 16; color: root.kindColour(modelData.kind === "main" || modelData.kind === "overlay" ? "video" : modelData.kind) }
                        Text {
                            Layout.fillWidth: true
                            text: modelData.name
                            color: modelData.off ? Skin.c.textDim : Skin.c.text
                            font.pixelSize: Ui.textSmall
                            font.weight: Font.DemiBold
                            elide: Text.ElideRight
                        }
                        Button {
                            kind: "ghost"; small: true
                            iconName: modelData.kind === "audio" ? (modelData.off ? "volume-x" : "volume-2")
                                                                 : (modelData.off ? "eye-off" : "eye")
                            onClicked: root.tracks.toggle(index)
                            Accessible.name: modelData.name
                        }
                    }
                }
            }
        }
    }

    // ── the clips ───────────────────────────────────────────────────────────
    Flickable {
        id: flick
        x: root.headerW; y: root.rulerH
        width: root.width - root.headerW
        height: root.height - root.rulerH
        contentWidth: Math.max(width, (root.tracks ? root.tracks.length : 0) * root.zoom)
        contentHeight: root.rows.length * root.trackH
        clip: true
        interactive: false
        boundsBehavior: Flickable.StopAtBounds
        onWidthChanged: if (root.tracks) root.tracks.setViewWidth(width)
        B.ScrollBar.horizontal: B.ScrollBar { policy: B.ScrollBar.AsNeeded }
        B.ScrollBar.vertical: B.ScrollBar { policy: B.ScrollBar.AsNeeded }

        Repeater {
            model: root.rows.length
            delegate: Rectangle {
                required property int index
                y: index * root.trackH
                width: flick.contentWidth; height: root.trackH
                color: index % 2 ? Skin.c.console : Qt.lighter(Skin.c.console, 1.12)
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Skin.c.line }
            }
        }

        Repeater {
            model: root.tracks ? root.tracks.model : null
            delegate: Item {
                id: clipItem
                required property string clipId
                required property int row
                required property real start
                required property real length
                required property string kind
                required property string label
                required property bool selected
                x: start * root.zoom
                y: row * root.trackH + 4
                width: Math.max(3, length * root.zoom)
                height: root.trackH - 8
                opacity: root.rows[row] && root.rows[row].off ? 0.4 : 1  // a hidden or muted track's
                readonly property color tone: root.kindColour(kind)
                // the part of the clip on screen
                readonly property real visL: Math.max(0, flick.contentX - x)
                readonly property real visR: Math.min(width, flick.contentX + flick.width - x)

                Rectangle {
                    anchors.fill: parent
                    radius: 5
                    color: Qt.darker(clipItem.tone, 1.35)
                }
                ClipFill {
                    x: clipItem.visL + 1
                    y: 2
                    width: Math.max(0, clipItem.visR - clipItem.visL - 2)
                    height: parent.height - 4
                    visible: width > 1
                    tracks: root.tracks
                    clipId: clipItem.clipId
                    offset: clipItem.visL
                    waveColour: Qt.lighter(clipItem.tone, 1.6)
                }
                // its name, kept in view while the clip scrolls by
                Rectangle {
                    visible: clipItem.width > 24
                    x: Math.min(Math.max(4, clipItem.visL + 4), Math.max(4, clipItem.width - width - 4))
                    y: 4
                    width: Math.min(name.implicitWidth + 10, clipItem.width - 8)
                    height: name.implicitHeight + 4
                    radius: 3
                    color: "#B0000000"
                    Text {
                        id: name
                        anchors.fill: parent
                        anchors.leftMargin: 5
                        anchors.rightMargin: 5
                        text: clipItem.label
                        color: "#FFFFFF"
                        font.pixelSize: 11
                        elide: Text.ElideRight
                        verticalAlignment: Text.AlignVCenter
                    }
                }
                Rectangle {
                    anchors.fill: parent
                    radius: 5
                    color: "transparent"
                    border.width: clipItem.selected ? 2 : 1
                    border.color: clipItem.selected ? Skin.c.text : Qt.darker(clipItem.tone, 2.2)
                }
            }
        }

        // where an edge snapped to
        Rectangle {
            visible: root.tracks && root.tracks.snapAt >= 0
            x: (root.tracks ? root.tracks.snapAt : 0) * root.zoom
            width: 1; height: flick.contentHeight
            color: Skin.c.warn
        }
        // the playhead
        Rectangle {
            x: root.playX - 1
            width: 2; height: Math.max(flick.height, flick.contentHeight)
            color: Skin.c.bad
        }

        MouseArea {
            id: mouse
            width: flick.contentWidth; height: Math.max(flick.height, flick.contentHeight)
            hoverEnabled: true
            acceptedButtons: Qt.LeftButton
            property string over: ""
            cursorShape: over === "trim" ? Qt.SizeHorCursor
                       : over === "move" ? (pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor) : Qt.ArrowCursor
            function rowAt(y) { return Math.floor(y / root.trackH) }
            onPressed: function(m) {
                root.forceActiveFocus()
                root.tracks.press(m.x, rowAt(m.y))
            }
            onPositionChanged: function(m) {
                if (!pressed) { over = root.tracks.cursorAt(m.x, rowAt(m.y)); return }
                root.tracks.motion(m.x, rowAt(m.y))
                // near an edge while dragging: the view follows
                if (m.x > flick.contentX + flick.width - 24) root.scrollTo(flick.contentX + 12)
                else if (m.x < flick.contentX + 24) root.scrollTo(flick.contentX - 12)
            }
            onReleased: root.tracks.release()
            onWheel: function(w) {
                if (w.modifiers & Qt.ControlModifier) {
                    var at = w.x / root.zoom, onScreen = w.x - flick.contentX
                    root.tracks.zoomBy(Math.pow(1.0015, w.angleDelta.y))
                    root.scrollTo(at * root.zoom - onScreen)
                } else if ((w.modifiers & Qt.ShiftModifier) || w.angleDelta.x !== 0) {
                    root.scrollTo(flick.contentX - (w.angleDelta.x || w.angleDelta.y) / 2)
                } else if (flick.contentHeight > flick.height) {
                    flick.contentY = Math.max(0, Math.min(flick.contentHeight - flick.height, flick.contentY - w.angleDelta.y / 2))
                } else {
                    w.accepted = false
                }
            }
        }
    }
}
