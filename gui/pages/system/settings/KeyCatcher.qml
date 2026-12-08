import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// Waits for a key press for one action; Use it gives the action that key
// (the part asks first when it's taken), No key takes its key away.
B.Popup {
    id: root
    property var part: null
    property string action: ""
    property int slot: 0
    property string key: ""
    parent: B.Overlay.overlay
    anchors.centerIn: parent
    modal: true
    closePolicy: B.Popup.NoAutoClose
    padding: Ui.s5
    width: 420

    function ask(aid, which) {
        action = aid
        slot = which
        key = ""
        open()
        catcher.forceActiveFocus()
    }
    function finish(value) {
        close()
        if (part) part.setKey(action, slot, value)
    }

    background: Rectangle {
        radius: Ui.radiusLarge
        color: Skin.c.card
        border.color: Skin.c.lineStrong
    }
    B.Overlay.modal: Rectangle { color: "#80000000" }

    contentItem: ColumnLayout {
        spacing: Ui.s3
        Heading {
            text: root.part ? root.part.actionName(root.action) : ""
            Layout.fillWidth: true
            horizontalAlignment: Text.AlignHCenter
        }
        Hint {
            text: qsTr("hotkeys.press")
            Layout.fillWidth: true
            horizontalAlignment: Text.AlignHCenter
            font.pixelSize: Ui.text
        }
        Rectangle {
            id: catcher
            Layout.fillWidth: true
            implicitHeight: 64
            radius: Ui.radius
            color: Skin.c.field
            border.width: activeFocus ? 2 : 1
            border.color: activeFocus ? Skin.c.focus : Skin.c.line
            focus: true
            Text {
                anchors.centerIn: parent
                text: root.key === "" ? "…" : root.key
                color: Skin.c.text
                font.pixelSize: 24
                font.weight: Font.Bold
                font.family: Ui.mono
            }
            Keys.onPressed: function(event) {
                event.accepted = true
                var name = root.part ? root.part.keyName(event.key, event.modifiers) : ""
                if (name !== "") root.key = name
            }
            Keys.onShortcutOverride: function(event) { event.accepted = true }
            MouseArea { anchors.fill: parent; onClicked: catcher.forceActiveFocus() }
        }
        RowLayout {
            Layout.alignment: Qt.AlignHCenter
            spacing: Ui.s2
            Button { kind: "primary"; text: qsTr("hotkeys.use"); enabled: root.key !== ""; focusPolicy: Qt.NoFocus; onClicked: root.finish(root.key) }
            Button { text: qsTr("hotkeys.none"); focusPolicy: Qt.NoFocus; onClicked: root.finish("") }
            Button { text: qsTr("hotkeys.cancel"); focusPolicy: Qt.NoFocus; onClicked: root.close() }
        }
    }
}
