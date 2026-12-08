import QtQuick
import QtQuick.Controls.Basic as B
import WbCore

// A menu in the app's look.
B.Menu {
    id: root
    padding: 4
    delegate: MenuItem {}
    background: Rectangle {
        implicitWidth: 230
        radius: Ui.radius
        color: Skin.c.raised
        border.color: Skin.c.lineStrong
    }
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Ui.quick } }
}
