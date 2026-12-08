import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// A note in the corner when a job is done: Open, Show in folder.  It goes away
// by itself after a while (not while the pointer is on it).
Rectangle {
    id: root
    property string tone: "ok"
    property string text: ""
    property string path: ""
    function show(t, msg, p) {
        tone = t; text = msg; path = p
        state = "shown"
        timer.restart()
    }
    width: Math.min(460, row.implicitWidth + Ui.s4 * 2)
    height: 56
    radius: Ui.radius
    color: Skin.c.raised
    border.color: tone === "bad" ? Skin.c.bad : Skin.c.lineStrong
    anchors.right: parent.right
    anchors.rightMargin: Ui.s5
    y: parent.height
    opacity: 0
    z: 50
    states: State {
        name: "shown"
        PropertyChanges { root.y: root.parent.height - root.height - 44; root.opacity: 1 }
    }
    transitions: Transition { NumberAnimation { properties: "y,opacity"; duration: Ui.smooth; easing.type: Easing.OutCubic } }
    Timer { id: timer; interval: 9000; onTriggered: if (!hover.hovered) root.state = "" ; else restart() }
    HoverHandler { id: hover }
    RowLayout {
        id: row
        anchors.verticalCenter: parent.verticalCenter
        anchors.left: parent.left
        anchors.leftMargin: Ui.s4
        spacing: Ui.s3
        Icon { name: root.tone === "bad" ? "circle-alert" : "circle-check"; size: 20; color: root.tone === "bad" ? Skin.c.bad : Skin.c.ok }
        Label { text: root.text; wrapMode: Text.NoWrap; elide: Text.ElideMiddle; Layout.maximumWidth: 220 }
        Button { small: true; text: qsTr("btn.open"); visible: root.path !== ""; onClicked: { App.openFile(root.path); root.state = "" } }
        Button { small: true; kind: "ghost"; iconName: "folder-open"; visible: root.path !== ""; onClicked: { App.showInFolder(root.path); root.state = "" } }
        Button { small: true; kind: "ghost"; iconName: "x"; onClicked: root.state = "" }
    }
}
