import QtQuick
import QtQuick.Controls.Basic as B
import WbCore

// What a job printed (the page's log), newest at the bottom, follows as it grows.
Rectangle {
    id: root
    property var log: null          // a gui.kit.page.Log
    property int lines: 6
    implicitHeight: lines * 18 + 16
    implicitWidth: 400
    radius: Ui.radiusSmall
    color: Skin.c.console
    border.color: Skin.c.line
    B.ScrollView {
        id: sv
        anchors.fill: parent
        anchors.margins: 1
        B.TextArea {
            id: ta
            readOnly: true
            text: root.log ? root.log.text : ""
            color: Skin.c.consoleText
            font.family: Ui.mono
            font.pixelSize: Ui.textSmall
            wrapMode: TextEdit.WrapAnywhere
            selectByMouse: true
            selectionColor: Skin.c.accent
            padding: Ui.s2
            background: null
            onTextChanged: cursorPosition = length
        }
    }
}
