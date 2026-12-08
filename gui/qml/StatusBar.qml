import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// The strip along the bottom: what the app is doing now.
Rectangle {
    id: root
    implicitHeight: 28
    color: Skin.c.sidebar
    Rectangle { width: parent.width; height: 1; color: Skin.c.line }
    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: Ui.s4
        anchors.rightMargin: Ui.s4
        spacing: Ui.s2
        Rectangle {
            width: 7; height: 7; radius: 4
            color: App.tone === "bad" ? Skin.c.bad : App.tone === "ok" ? Skin.c.ok : Skin.c.textDim
            visible: App.status !== ""
        }
        Text {
            text: App.status === "" ? qsTr("app.status.ready") : App.status
            color: App.tone === "bad" ? Skin.c.bad : Skin.c.textDim
            font.pixelSize: Ui.textSmall
            Layout.fillWidth: true
            elide: Text.ElideRight
        }
    }
}
