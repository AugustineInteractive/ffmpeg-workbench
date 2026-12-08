import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// The Cutting Room's timeline (a gui.kit.timeline.TimeRange): the kept part with
// its in (green) and out (red) handles, the playhead, a time on every tick, and
// optionally the keyframes (where a lossless cut can start) and other clips.
// Drag a handle or the playhead; , and . move the one used last by a frame
// (Shift: a second); i and o set in and out at the playhead; Home and End jump.
//   CutBar { range: page.parts.timeline; ticks: page.keyframes }
ColumnLayout {
    id: root
    property var range: null
    property var ticks: []          // keyframe times, drawn above the track
    property var bands: []          // other parts: [{start, end, label}]
    property int barHeight: 92
    readonly property real dur: range ? range.length : 0
    readonly property color inColour: Skin.c.ok
    readonly property color bandColour: Skin.c.accent
    readonly property color outColour: Skin.c.bad
    spacing: Ui.s1
    Layout.fillWidth: true

    Rectangle {
        id: track
        Layout.fillWidth: true
        Layout.preferredHeight: root.barHeight
        radius: Ui.radiusSmall
        color: Skin.c.console
        border.width: track.activeFocus ? 2 : 1
        border.color: track.activeFocus ? Skin.c.focus : Skin.c.line
        activeFocusOnTab: true
        readonly property real pad: 18
        readonly property real w: width - pad * 2
        readonly property real mid: height / 2 + 2
        function x2t(x) { return root.dur <= 0 ? 0 : Math.max(0, Math.min(root.dur, (x - pad) / w * root.dur)) }
        function t2x(t) { return root.dur <= 0 ? pad : pad + t / root.dur * w }

        // the track, and the other clips on it
        Rectangle {
            visible: root.dur > 0
            x: track.pad; width: track.w
            y: track.mid - 4; height: 8; radius: 4
            color: Skin.c.line
        }
        Repeater {
            model: root.dur > 0 ? root.bands : []
            delegate: Rectangle {
                required property var modelData
                x: track.t2x(modelData.start)
                width: Math.max(2, track.t2x(modelData.end) - x)
                y: track.mid - 12; height: 24; radius: 3
                color: Qt.rgba(root.bandColour.r, root.bandColour.g, root.bandColour.b, 0.18)
                border.color: Qt.rgba(root.bandColour.r, root.bandColour.g, root.bandColour.b, 0.5)
                Text {
                    anchors.centerIn: parent
                    visible: parent.width > implicitWidth + 4
                    text: modelData.label || ""
                    color: Skin.c.textDim
                    font.pixelSize: 10
                }
            }
        }
        // ticks with their times
        Repeater {
            model: root.dur > 0 ? 11 : 0
            delegate: Item {
                required property int index
                readonly property real at: root.dur * index / 10
                x: track.t2x(at)
                Rectangle { x: 0; y: track.mid + 8; width: 1; height: 6; color: Skin.c.lineStrong }
                Text {
                    anchors.horizontalCenter: parent.left
                    y: track.mid + 15
                    text: root.dur < 60 ? Tools.clock(parent.at) : Tools.clock(parent.at).replace(/\.\d$/, "")
                    color: Skin.c.textDim
                    font.family: Ui.mono
                    font.pixelSize: 9
                }
            }
        }
        // the keyframes
        Repeater {
            model: root.dur > 0 ? root.ticks : []
            delegate: Rectangle {
                required property var modelData
                x: track.t2x(modelData)
                y: track.mid - 13; width: 1; height: 6
                color: Skin.c.textDim
            }
        }
        // the kept part
        Rectangle {
            visible: root.range && root.range.handles && root.dur > 0
            x: track.t2x(root.range ? root.range.start : 0)
            width: Math.max(2, track.t2x(root.range ? root.range.end : 0) - x)
            y: track.mid - 4; height: 8; radius: 4
            color: Skin.c.accent
        }
        Text {
            visible: root.range && root.range.handles && root.dur > 0
            readonly property real cx: (track.t2x(root.range ? root.range.start : 0) + track.t2x(root.range ? root.range.end : 0)) / 2
            x: Math.max(4, Math.min(track.width - width - 4, cx - width / 2))
            y: 4
            text: root.range ? Tools.clock(root.range.end - root.range.start) : ""
            color: Skin.c.text
            font.family: Ui.mono
            font.pixelSize: Ui.textSmall
            font.weight: Font.DemiBold
        }
        // the handles
        Repeater {
            model: root.range && root.range.handles && root.dur > 0 ? ["start", "end"] : []
            delegate: Rectangle {
                required property string modelData
                readonly property bool first: modelData === "start"
                readonly property real at: first ? root.range.start : root.range.end
                x: track.t2x(at) - width / 2
                y: track.mid - height / 2
                width: 14; height: 30
                radius: 5
                color: first ? root.inColour : root.outColour
                border.color: "white"
                border.width: 1
                Rectangle { anchors.centerIn: parent; width: 2; height: 12; radius: 1; color: "white"; opacity: 0.8 }
            }
        }
        // the playhead
        Item {
            visible: root.dur > 0
            x: track.t2x(root.range ? root.range.playhead : 0)
            Rectangle { x: -1; y: 14; width: 2; height: track.height - 30; color: Skin.c.warn }
            Rectangle { x: -5; y: 10; width: 10; height: 10; radius: 2; rotation: 45; color: Skin.c.warn }
        }
        Text {
            anchors.centerIn: parent
            visible: root.dur <= 0
            text: qsTr("trimmer.load_a_video_to_see_the_timeline")
            color: Skin.c.textDim
            font.pixelSize: Ui.textSmall
        }

        MouseArea {
            anchors.fill: parent
            enabled: root.dur > 0
            property string dragging: ""
            onPressed: function(m) {
                track.forceActiveFocus()
                var best = "playhead", near = 14
                if (root.range.handles) {
                    var ds = Math.abs(m.x - track.t2x(root.range.start))
                    var de = Math.abs(m.x - track.t2x(root.range.end))
                    if (ds <= near && ds <= de) best = "start"
                    else if (de <= near) best = "end"
                }
                dragging = best
                root.range.drag(best, track.x2t(m.x))
            }
            onPositionChanged: function(m) { if (pressed) root.range.drag(dragging, track.x2t(m.x)) }
            onReleased: dragging = ""
            cursorShape: Qt.PointingHandCursor
        }
        Keys.onPressed: function(e) {
            if (!root.range) return
            var fps = root.range.rate || 30
            var step = (e.modifiers & Qt.ShiftModifier) ? Math.round(fps) : 1
            if (e.key === Qt.Key_Period || e.key === Qt.Key_Greater) { root.range.step_frames(step); e.accepted = true }
            else if (e.key === Qt.Key_Comma || e.key === Qt.Key_Less) { root.range.step_frames(-step); e.accepted = true }
            else if (e.key === Qt.Key_I) { root.range.mark_in(); e.accepted = true }
            else if (e.key === Qt.Key_O) { root.range.mark_out(); e.accepted = true }
            else if (e.key === Qt.Key_Home) { root.range.drag("playhead", 0); e.accepted = true }
            else if (e.key === Qt.Key_End) { root.range.drag("playhead", root.dur); e.accepted = true }
            else if (e.key === Qt.Key_Left) { root.range.drag("playhead", root.range.playhead - 1); e.accepted = true }
            else if (e.key === Qt.Key_Right) { root.range.drag("playhead", root.range.playhead + 1); e.accepted = true }
        }
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: Ui.s3
        Text {
            visible: root.range && root.range.handles && root.dur > 0
            text: "● " + (root.range ? Tools.clock(root.range.start) : "")
            color: root.inColour
            font.family: Ui.mono
            font.pixelSize: Ui.textSmall
        }
        Text {
            visible: root.dur > 0
            text: "◆ " + (root.range ? Tools.clock(root.range.playhead) : "")
            color: Skin.c.warn
            font.family: Ui.mono
            font.pixelSize: Ui.textSmall
            font.weight: Font.DemiBold
        }
        Text {
            visible: root.range && root.range.handles && root.dur > 0
            text: "● " + (root.range ? Tools.clock(root.range.end) : "")
            color: root.outColour
            font.family: Ui.mono
            font.pixelSize: Ui.textSmall
        }
        Hint {
            text: root.range && root.range.handles ? qsTr("cutting.bar_keys") : qsTr("cutting.bar_keys_playhead")
            visible: root.dur > 0
            Layout.fillWidth: true
            horizontalAlignment: Text.AlignRight
        }
    }
}
