import QtQuick
import QtQuick.Window
import WbCore

// A see-through cover over the screen: click the window to record (Esc: none).
// clicked(x, y) is where, on the screen; the cover is gone by then.
Window {
    id: win
    signal clickedAt(int x, int y)
    flags: Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
    color: "#0D000000"
    visibility: Window.Hidden
    function begin() { showFullScreen(); raise(); requestActivate(); area.forceActiveFocus() }
    Rectangle {
        anchors.centerIn: parent
        width: col.implicitWidth + 60
        height: col.implicitHeight + 40
        radius: 12
        color: "#1A1A2E"
        Column {
            id: col
            anchors.centerIn: parent
            spacing: 6
            Text { anchors.horizontalCenter: parent.horizontalCenter; color: "#FFFFFF"; font.pixelSize: 24; font.weight: Font.Bold; text: qsTr("screen_recorder.click_on_the_window_you_want_to_record") }
            Text { anchors.horizontalCenter: parent.horizontalCenter; color: "#AAAAAA"; font.pixelSize: 13; text: qsTr("screen_recorder.press_esc_to_cancel") }
        }
    }
    MouseArea {
        id: area
        anchors.fill: parent
        cursorShape: Qt.PointingHandCursor
        focus: true
        Keys.onEscapePressed: win.close()
        onClicked: function(m) {
            var k = Screen.devicePixelRatio
            var x = Math.round((win.x + m.x) * k), y = Math.round((win.y + m.y) * k)
            win.close()
            win.clickedAt(x, y)
        }
    }
}
