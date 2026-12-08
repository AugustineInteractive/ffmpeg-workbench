import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// The Video Collage's layout, edited on a picture of it: every place shows its
// clip (place i holds clip i).  Drop files on a place (or click an empty one) to
// put clips there; drag a clip onto another place to swap them; click to choose
// (Ctrl: several), × to take one out.  Files dropped elsewhere go at the end.
Item {
    id: root
    property var page: null
    readonly property var clips: page ? page.parts.clips : null
    readonly property var rows: clips ? clips.rows : []
    property string fillMode: "fit"
    implicitHeight: 380
    Layout.fillWidth: true

    readonly property var tints: [Skin.c.accent, Skin.c.ok, Skin.c.warn, Skin.c.pink, Skin.c.bad]

    DropArea {
        anchors.fill: parent
        onDropped: function(drop) { if (drop.hasUrls && root.clips.drop(drop.urls, -1)) drop.acceptProposedAction() }
    }

    // the output picture, its shape kept
    Rectangle {
        id: canvas
        readonly property real k: Math.min(root.width / Math.max(0.01, root.page.aspect), root.height)
        width: k * root.page.aspect
        height: k
        anchors.centerIn: parent
        color: root.page.background
        border.color: Skin.c.lineStrong
        radius: 2

        Repeater {
            model: root.page.cells
            delegate: Item {
                id: cell
                required property var modelData
                readonly property int cellIndex: modelData.index
                readonly property var clip: cellIndex < root.rows.length ? root.rows[cellIndex] : null
                readonly property color tint: root.tints[cellIndex % root.tints.length]
                readonly property bool roomy: width >= 70 && height >= 40
                x: modelData.x * canvas.width
                y: modelData.y * canvas.height
                width: Math.max(2, modelData.w * canvas.width)
                height: Math.max(2, modelData.h * canvas.height)
                z: cellIndex > 0 && root.page.cells.length === 3 && modelData.w < 0.5 ? 2 : 1

                // its outline, over the picture: chosen, or where a drop would go
                Rectangle {
                    anchors.fill: parent
                    z: 2
                    color: "transparent"
                    border.width: cell.clip && cell.clip.chosen ? 3 : (drop.containsDrag ? 3 : 1)
                    border.color: (cell.clip && cell.clip.chosen) || drop.containsDrag ? Skin.c.focus
                                : Qt.rgba(cell.tint.r, cell.tint.g, cell.tint.b, 0.8)
                }
                Rectangle {
                    anchors.fill: parent
                    color: cell.clip ? Qt.darker(cell.tint, 2.2) : Qt.rgba(cell.tint.r, cell.tint.g, cell.tint.b, 0.12)
                    clip: true
                    Image {
                        anchors.fill: parent
                        anchors.margins: 1
                        source: cell.clip ? cell.clip.thumb : ""
                        fillMode: root.fillMode === "fill" ? Image.PreserveAspectCrop : Image.PreserveAspectFit
                        asynchronous: true
                        smooth: true
                        visible: status === Image.Ready
                    }
                    // an empty place: what to do with it
                    Column {
                        anchors.centerIn: parent
                        visible: !cell.clip && cell.height >= 24 && cell.width >= 24
                        spacing: 2
                        Icon { anchors.horizontalCenter: parent.horizontalCenter; name: "plus"; size: Math.min(22, cell.height / 3); color: cell.tint }
                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            visible: cell.roomy
                            text: "#" + (cell.cellIndex + 1)
                            color: Skin.c.textDim
                            font.pixelSize: 11
                        }
                    }
                    // a filled one: its number and name
                    Rectangle {
                        visible: cell.clip !== null && cell.width >= 22 && cell.height >= 16
                        anchors.left: parent.left; anchors.bottom: parent.bottom; anchors.right: parent.right
                        height: Math.min(20, cell.height / 2.5)
                        color: "#A0000000"
                        Text {
                            anchors.fill: parent
                            anchors.leftMargin: 4; anchors.rightMargin: 4
                            verticalAlignment: Text.AlignVCenter
                            text: cell.roomy && cell.clip ? (cell.cellIndex + 1) + "  " + cell.clip.shown : String(cell.cellIndex + 1)
                            color: "white"
                            font.pixelSize: 11
                            font.weight: Font.DemiBold
                            elide: Text.ElideRight
                        }
                    }
                }
                // the remove button, on a filled place under the pointer
                Rectangle {
                    visible: cell.clip !== null && hover.hovered && cell.roomy
                    anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 3
                    width: 20; height: 20; radius: 10
                    color: "#C0000000"
                    Icon { anchors.centerIn: parent; name: "x"; size: 12; color: "white" }
                    MouseArea { anchors.fill: parent; onClicked: root.clips.remove(cell.cellIndex) }
                    z: 3
                }
                HoverHandler { id: hover }

                // what's dragged when a clip is moved to another place
                Item {
                    id: ghost
                    width: cell.width; height: cell.height
                    property int cellIndex: cell.cellIndex
                    Drag.active: area.drag.active
                    Drag.source: ghost
                    Drag.hotSpot.x: width / 2
                    Drag.hotSpot.y: height / 2
                    Rectangle {
                        anchors.fill: parent
                        visible: area.drag.active
                        color: "transparent"
                        border.width: 2
                        border.color: Skin.c.focus
                        opacity: 0.8
                    }
                }
                MouseArea {
                    id: area
                    anchors.fill: parent
                    cursorShape: cell.clip ? (drag.active ? Qt.ClosedHandCursor : Qt.OpenHandCursor) : Qt.PointingHandCursor
                    drag.target: cell.clip ? ghost : null
                    onClicked: function(m) {
                        if (cell.clip) root.clips.select(cell.cellIndex, (m.modifiers & Qt.ControlModifier) !== 0)
                        else root.clips.add_at(cell.cellIndex)
                    }
                    onReleased: {
                        if (ghost.Drag.active) ghost.Drag.drop()
                        ghost.x = 0; ghost.y = 0
                    }
                }
                DropArea {
                    id: drop
                    anchors.fill: parent
                    onDropped: function(e) {
                        if (e.source && e.source.cellIndex !== undefined) {
                            root.clips.swap(e.source.cellIndex, cell.cellIndex)
                            e.accept()
                        } else if (e.hasUrls && root.clips.drop(e.urls, cell.cellIndex)) {
                            e.acceptProposedAction()
                        }
                    }
                }
            }
        }
    }
}
