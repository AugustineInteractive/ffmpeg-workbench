import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// A tool: its icon and name, what it does - or why it fits the file - and Open.
Card {
    id: root
    property var tool: ({})
    Accessible.name: tool.title || ""
    RowLayout {
        Layout.fillWidth: true
        spacing: Ui.s3
        Rectangle {
            width: 36; height: 36; radius: 9
            color: Skin.c.raised
            Icon { anchors.centerIn: parent; name: root.tool.icon || ""; size: 18; color: root.hot ? Skin.c.accent : Skin.c.text }
        }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 1
            Text {
                text: root.tool.title || ""
                color: Skin.c.text
                font.pixelSize: Ui.text
                font.weight: Font.DemiBold
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
            Hint {
                text: root.tool.reason || root.tool.blurb || ""
                color: root.tool.reason ? Skin.c.warn : Skin.c.textDim
                visible: text !== ""
                maximumLineCount: 2
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
        }
        Text {
            text: qsTr("start.open")
            color: Skin.c.accent
            font.pixelSize: Ui.textSmall
            font.weight: Font.DemiBold
            opacity: root.hot ? 1 : 0.75
        }
    }
}
