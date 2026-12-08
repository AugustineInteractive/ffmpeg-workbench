import QtQuick
import QtQuick.Window
import WbCore

// Reaction mode: the video reacted to fills the screen (frameless, above every
// window) while the camera records you; you, small, in the corner.  Esc (or
// closing it) stops; so does the video ending, unless it loops.
Window {
    id: win
    property var feeds: null
    readonly property bool isOpen: feeds ? feeds.isOpen : false
    flags: Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
    color: "#000000"
    visibility: Window.Hidden
    onIsOpenChanged: {
        if (isOpen) { hint.opacity = 1; hintTimer.restart(); showFullScreen(); raise(); requestActivate(); keys.forceActiveFocus() }
        else close()
    }
    onClosing: if (feeds && feeds.isOpen) feeds.close()

    FrameView { anchors.fill: parent; preview: win.feeds ? win.feeds.video : null }
    Rectangle {
        width: parent.width / 5
        height: parent.height / 5
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.margins: 16
        color: "#000000"
        border.color: "#60FFFFFF"
        FrameView { anchors.fill: parent; anchors.margins: 1; preview: win.feeds ? win.feeds.me : null }
    }
    Text {
        id: hint
        x: 20; y: 20
        color: "#FFFFFF"
        font.pixelSize: 20
        font.weight: Font.Bold
        style: Text.Outline
        styleColor: "#000000"
        text: qsTr("webcam.react_hint")
        Behavior on opacity { NumberAnimation { duration: 400 } }
    }
    Timer { id: hintTimer; interval: 4000; onTriggered: hint.opacity = 0 }
    MouseArea {
        id: keys
        anchors.fill: parent
        cursorShape: Qt.BlankCursor
        focus: true
        Keys.onEscapePressed: if (win.feeds) win.feeds.close()
    }
}
