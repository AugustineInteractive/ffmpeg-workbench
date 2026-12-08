import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// A video's frame with boxes drawn over it and dragged (Privacy Blur's regions,
// the Text Blurrer's finds), and a bar to move through the video.  The editor
// (Python) gives boxes, videoWidth, videoHeight and takes press(x, y, grab),
// drag_to(x, y), release(), hover(x, y), leave() - all in the video's pixels.
ColumnLayout {
    id: root
    property var preview: null
    property var editor: null
    property var scrub: null
    property int maxHeight: 460
    signal deletePressed()
    spacing: Ui.s2
    Layout.fillWidth: true

    Item {
        id: holder
        Layout.fillWidth: true
        readonly property real ratio: root.editor && root.editor.videoWidth > 0
            ? root.editor.videoHeight / root.editor.videoWidth : 9 / 16
        Layout.preferredHeight: Math.min(root.maxHeight, width * ratio)
        Preview { id: pv; anchors.fill: parent; preview: root.preview; controls: false }
        BoxOverlay {
            id: overlay
            objectName: "boxOverlay"
            anchors.fill: parent
            anchors.margins: 1
            videoWidth: root.editor ? root.editor.videoWidth : 0
            videoHeight: root.editor ? root.editor.videoHeight : 0
            boxes: root.editor ? root.editor.boxes : []
            visible: root.preview && root.preview.source !== ""
            onPressedAt: (x, y) => root.editor.press(x, y, overlay.grab)
            onDraggedTo: (x, y) => root.editor.drag_to(x, y)
            onReleased: root.editor.release()
            onHoveredAt: (x, y) => root.editor.hover(x, y)
            onExited: root.editor.leave()
            onDeletePressed: root.deletePressed()
        }
    }
    RangeBar { range: root.scrub; barHeight: 34 }
}
