import QtQuick
import QtQuick.Window
import WbCore

// The whole screen dimmed: drag a rectangle round what to record (Esc: none).
// picked(x, y, w, h) is in the screen's own pixels, as the recorder takes them.
Window {
    id: win
    signal picked(int x, int y, int w, int h)
    flags: Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
    color: "#4D000000"
    visibility: Window.Hidden
    function begin() {
        box.visible = false
        showFullScreen()
        raise()
        requestActivate()
        area.forceActiveFocus()
    }
    Rectangle {
        id: box
        visible: false
        color: "#22FFFFFF"
        border.color: "#FF3B30"
        border.width: 3
    }
    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        y: 40
        color: "#FFFFFF"
        font.pixelSize: 18
        font.weight: Font.DemiBold
        style: Text.Outline
        styleColor: "#000000"
        text: qsTr("screen_recorder.select_area") + "   ·   " + qsTr("screen_recorder.press_esc_to_cancel")
    }
    MouseArea {
        id: area
        anchors.fill: parent
        cursorShape: Qt.CrossCursor
        focus: true
        property real sx: 0
        property real sy: 0
        Keys.onEscapePressed: win.close()
        onPressed: function(m) { sx = m.x; sy = m.y; box.x = sx; box.y = sy; box.width = 1; box.height = 1; box.visible = true }
        onPositionChanged: function(m) {
            box.x = Math.min(sx, m.x); box.y = Math.min(sy, m.y)
            box.width = Math.abs(m.x - sx); box.height = Math.abs(m.y - sy)
        }
        onReleased: function(m) {
            var k = Screen.devicePixelRatio
            var x = Math.round((win.x + box.x) * k), y = Math.round((win.y + box.y) * k)
            var w = Math.round(box.width * k), h = Math.round(box.height * k)
            win.close()
            win.picked(x, y, w - w % 2, h - h % 2)
        }
    }
}
