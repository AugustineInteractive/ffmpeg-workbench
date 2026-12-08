import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore

// A menu item in the app's look: its text, an icon, its key on the right.
B.MenuItem {
    id: root
    property string iconName: ""
    property string shortcutText: ""
    implicitHeight: 30
    implicitWidth: Math.max(220, row.implicitWidth + 24)
    hoverEnabled: true
    contentItem: RowLayout {
        id: row
        spacing: Ui.s2
        Icon {
            name: root.checkable ? (root.checked ? "check" : "") : root.iconName
            size: 15
            color: root.highlighted ? Skin.c.text : Skin.c.textDim
            Layout.preferredWidth: 16
            visible: true
        }
        Text {
            text: root.text
            color: root.enabled ? Skin.c.text : Skin.c.textDim
            font.pixelSize: Ui.text
            Layout.fillWidth: true
            elide: Text.ElideRight
        }
        Text {
            text: root.shortcutText
            visible: text !== ""
            color: Skin.c.textDim
            font.pixelSize: Ui.textSmall
        }
        Icon { name: root.subMenu ? "chevron-right" : ""; size: 14; color: Skin.c.textDim }
    }
    indicator: Item {}
    arrow: Item {}
    background: Rectangle {
        radius: Ui.radiusSmall - 2
        color: root.highlighted ? Skin.c.accentSoft : "transparent"
    }
}
