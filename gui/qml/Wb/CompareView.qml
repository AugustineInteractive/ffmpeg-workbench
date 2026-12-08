import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as B
import WbCore

// A video before and after the page's filter (gui.kit.compare.Compare): one over
// the other with a line to drag between them, or side by side.
//   CompareView { compare: page.parts.compare; afterLabel: qsTr("sharpen.sharpened") }
ColumnLayout {
    id: root
    property var compare: null
    property string beforeLabel: qsTr("preview.before")
    property string afterLabel: qsTr("preview.after")
    property bool split: true
    property real divide: 0.5
    property int viewHeight: 340
    property bool playable: true        // false: frames made one at a time (no Play)
    Layout.fillWidth: true
    spacing: Ui.s2

    Item {
        Layout.fillWidth: true
        Layout.preferredHeight: root.viewHeight
        // over each other, the line between them dragged
        Item {
            anchors.fill: parent
            visible: root.split
            Preview { id: under; anchors.fill: parent; preview: root.compare ? root.compare.before : null; controls: false }
            Item {
                anchors.fill: parent
                clip: true
                // the "after" side shows to the right of the line
                Item {
                    x: parent.width * root.divide
                    width: parent.width - x
                    height: parent.height
                    clip: true
                    Preview {
                        x: -parent.x
                        width: root.width
                        height: parent.height
                        preview: root.compare ? root.compare.after : null
                        controls: false
                        border.width: 0
                    }
                }
            }
            Rectangle {
                visible: root.compare && root.compare.length > 0
                x: parent.width * root.divide - 1
                width: 2; height: parent.height
                color: "white"
                opacity: 0.9
                Rectangle {
                    anchors.centerIn: parent
                    width: 28; height: 28; radius: 14
                    color: "white"
                    Icon { anchors.centerIn: parent; name: "chevrons-left-right"; size: 16; color: "#202020" }
                }
            }
            MouseArea {
                anchors.fill: parent
                enabled: root.compare && root.compare.length > 0
                cursorShape: Qt.SplitHCursor
                onPressed: function(m) { root.divide = Math.max(0.02, Math.min(0.98, m.x / width)) }
                onPositionChanged: function(m) { if (pressed) root.divide = Math.max(0.02, Math.min(0.98, m.x / width)) }
            }
            Tag { visible: root.compare && root.compare.length > 0; anchors.left: parent.left; anchors.top: parent.top; anchors.margins: Ui.s2; text: root.beforeLabel }
            Tag { visible: root.compare && root.compare.length > 0; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: Ui.s2; text: root.afterLabel; accent: true }
        }
        // side by side
        RowLayout {
            anchors.fill: parent
            visible: !root.split
            spacing: Ui.s2
            Preview { Layout.fillWidth: true; Layout.fillHeight: true; preview: root.split ? null : (root.compare ? root.compare.before : null); controls: false
                Tag { anchors.left: parent.left; anchors.top: parent.top; anchors.margins: Ui.s2; text: root.beforeLabel } }
            Preview { Layout.fillWidth: true; Layout.fillHeight: true; preview: root.split ? null : (root.compare ? root.compare.after : null); controls: false
                Tag { anchors.left: parent.left; anchors.top: parent.top; anchors.margins: Ui.s2; text: root.afterLabel; accent: true } }
        }
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: Ui.s2
        Button {
            iconName: root.compare && root.compare.isPlaying ? "square" : "play"
            text: root.compare && root.compare.isPlaying ? qsTr("preview.stop_live") : qsTr("preview.play_live")
            visible: root.playable
            enabled: root.compare && root.compare.length > 0
            onClicked: root.compare.toggle_play()
        }
        B.Slider {
            id: pos
            Layout.fillWidth: true
            from: 0
            to: root.compare ? Math.max(0.01, root.compare.length) : 1
            value: root.compare ? root.compare.at : 0
            enabled: root.compare && root.compare.length > 0
            onMoved: root.compare.seek(value)
            background: Rectangle {
                x: pos.leftPadding; y: pos.topPadding + pos.availableHeight / 2 - 2
                width: pos.availableWidth; height: 4; radius: 2; color: Skin.c.line
                Rectangle { width: pos.visualPosition * parent.width; height: 4; radius: 2; color: Skin.c.accent }
            }
            handle: Rectangle {
                x: pos.leftPadding + pos.visualPosition * (pos.availableWidth - width)
                y: pos.topPadding + pos.availableHeight / 2 - 7
                width: 14; height: 14; radius: 7; color: Skin.c.text
            }
        }
        Text {
            text: root.compare ? Tools.clock(root.compare.at) : ""
            color: Skin.c.textDim
            font.family: Ui.mono
            font.pixelSize: Ui.textSmall
        }
        Button {
            kind: "ghost"; small: true
            iconName: root.split ? "columns-2" : "split-square-horizontal"
            onClicked: root.split = !root.split
            B.ToolTip.text: root.split ? qsTr("preview.side_by_side") : qsTr("preview.split")
        }
    }
}
