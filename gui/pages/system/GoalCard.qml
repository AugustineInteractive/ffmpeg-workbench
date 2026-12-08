import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// A goal: its icon, what it is, what it's for.
Card {
    id: root
    property var goal: ({})
    padding: Ui.s4
    Accessible.name: goal.title || ""
    RowLayout {
        Layout.fillWidth: true
        spacing: Ui.s3
        Rectangle {
            Layout.alignment: Qt.AlignTop
            width: 40; height: 40; radius: 10
            color: root.hot ? Skin.c.accent : Skin.c.accentSoft
            Behavior on color { ColorAnimation { duration: Ui.quick } }
            Icon { anchors.centerIn: parent; name: root.goal.icon || ""; size: 20; color: root.hot ? Skin.c.textOnAccent : Skin.c.accent }
        }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2
            Text {
                text: root.goal.title || ""
                color: Skin.c.text
                font.pixelSize: Ui.textLarge - 1
                font.weight: Font.DemiBold
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Hint { text: root.goal.blurb || ""; Layout.fillWidth: true }
        }
    }
}
