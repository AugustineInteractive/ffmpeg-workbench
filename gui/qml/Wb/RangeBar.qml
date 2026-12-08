import QtQuick
import QtQuick.Layouts
import WbCore

// A part of a video and a playhead (gui.kit.timeline.TimeRange): drag the in and
// out handles or the playhead; , and . move the one used last a frame (Shift: a
// second); i and o set in and out at the playhead; Home and End jump.
//   RangeBar { range: page.parts.timeline; Layout.fillWidth: true }
ColumnLayout {
    id: root
    property var range: null
    property int barHeight: 64
    readonly property real dur: range ? range.length : 0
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
        readonly property real pad: 14
        readonly property real w: width - pad * 2
        function x2t(x) { return root.dur <= 0 ? 0 : Math.max(0, Math.min(root.dur, (x - pad) / w * root.dur)) }
        function t2x(t) { return root.dur <= 0 ? pad : pad + t / root.dur * w }

        // the ticks, a few per screen width
        Repeater {
            model: root.dur > 0 ? 11 : 0
            delegate: Rectangle {
                required property int index
                x: track.pad + index / 10 * track.w
                y: track.height - 10
                width: 1; height: 6
                color: Skin.c.lineStrong
            }
        }
        // the chosen part
        Rectangle {
            visible: root.range && root.range.handles && root.dur > 0
            x: track.t2x(root.range ? root.range.start : 0)
            width: Math.max(2, track.t2x(root.range ? root.range.end : 0) - x)
            y: 10; height: parent.height - 24
            radius: 4
            color: Skin.c.accentSoft
            border.color: Skin.c.accent
            border.width: 1
        }
        // the handles
        Repeater {
            model: root.range && root.range.handles && root.dur > 0 ? ["start", "end"] : []
            delegate: Rectangle {
                required property string modelData
                readonly property real at: modelData === "start" ? root.range.start : root.range.end
                x: track.t2x(at) - width / 2
                y: 6
                width: 12; height: track.height - 16
                radius: 4
                color: Skin.c.accent
                border.color: Qt.lighter(Skin.c.accent, 1.4)
                Rectangle { anchors.centerIn: parent; width: 2; height: 14; radius: 1; color: Skin.c.textOnAccent; opacity: 0.7 }
            }
        }
        // the playhead
        Rectangle {
            visible: root.dur > 0
            x: track.t2x(root.range ? root.range.playhead : 0) - 1
            y: 2
            width: 2; height: track.height - 4
            color: Skin.c.text
            Rectangle { anchors.horizontalCenter: parent.horizontalCenter; y: -2; width: 10; height: 10; radius: 5; color: Skin.c.text }
        }
        Text {
            anchors.centerIn: parent
            visible: root.dur <= 0
            text: qsTr("preview.no_file")
            color: Skin.c.textDim
            font.pixelSize: Ui.textSmall
        }

        MouseArea {
            anchors.fill: parent
            enabled: root.dur > 0
            preventStealing: true
            property string dragging: ""
            onPressed: function(m) {
                track.forceActiveFocus()
                var best = "playhead", near = 12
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
        Text {
            text: root.range ? Tools.clock(root.range.playhead) : ""
            color: Skin.c.accent
            font.family: Ui.mono
            font.pixelSize: Ui.textSmall
            font.weight: Font.DemiBold
        }
        Item { Layout.fillWidth: true }
        Text {
            visible: root.range && root.range.handles && root.dur > 0
            text: root.range ? Tools.clock(root.range.start) + "  →  " + Tools.clock(root.range.end)
                  + "   (" + Tools.clock(root.range.end - root.range.start) + ")" : ""
            color: Skin.c.textDim
            font.family: Ui.mono
            font.pixelSize: Ui.textSmall
        }
    }
}
