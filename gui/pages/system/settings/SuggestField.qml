import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// A box that takes anything typed, with a few suggestions to fill it from.
RowLayout {
    id: root
    property var variable: null
    property var suggestions: []
    property bool mono: false
    spacing: 4
    Field {
        id: field
        variable: root.variable
        mono: root.mono
        Layout.fillWidth: true
    }
    Button {
        iconName: "chevron-down"
        small: true
        visible: root.suggestions.length > 0
        onClicked: menu.open()
        B.ToolTip.text: qsTr("settings.suggestions")
        B.Popup {
            id: menu
            y: parent.height + 4
            x: parent.width - width
            width: Math.max(220, field.width)
            padding: 4
            background: Rectangle { radius: Ui.radiusSmall; color: Skin.c.raised; border.color: Skin.c.lineStrong }
            contentItem: Column {
                Repeater {
                    model: root.suggestions
                    delegate: B.ItemDelegate {
                        id: d
                        required property var modelData
                        width: menu.width - 8
                        height: 30
                        contentItem: Text {
                            text: d.modelData === "" ? qsTr("settings.suggestion_none") : d.modelData
                            color: d.modelData === "" ? Skin.c.textDim : Skin.c.text
                            font.pixelSize: Ui.text
                            font.family: root.mono ? Ui.mono : font.family
                            verticalAlignment: Text.AlignVCenter
                            elide: Text.ElideRight
                        }
                        background: Rectangle { radius: 4; color: d.hovered ? Skin.c.accentSoft : "transparent" }
                        onClicked: { root.variable.value = d.modelData; menu.close() }
                    }
                }
            }
        }
    }
}
