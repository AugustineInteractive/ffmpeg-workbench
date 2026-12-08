import QtQuick
import QtQuick.Window
import WbCore

// The countdown before a recording: a big number in the middle of the screen,
// above every window; gone before recording begins.
Window {
    id: win
    property var rec: null
    readonly property bool counting: rec ? rec.counting : false
    flags: Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowTransparentForInput
    color: "#000000"
    width: 220
    height: 160
    x: Screen.virtualX + (Screen.width - width) / 2
    y: Screen.virtualY + (Screen.height - height) / 2
    visible: counting
    Text {
        anchors.centerIn: parent
        text: win.rec ? String(win.rec.countLeft) : ""
        color: "#FFFFFF"
        font.pixelSize: 96
        font.weight: Font.Bold
    }
}
