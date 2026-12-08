import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// The layers, the one in front at the top: what each shows, the eye to hide or
// show it, arrows to move it to the front or the back.  A click chooses the
// layer the settings tabs edit; a file dropped on a row goes to that layer.
Section {
    id: root
    property var page: null
    readonly property var list: page ? page.parts.layer_list : null
    iconName: "layers"
    title: qsTr("webcam.layers")

    RowLayout {
        Layout.fillWidth: true
        Button { text: qsTr("webcam.add_layer"); small: true; enabled: root.list && !root.list.full; onClicked: root.list.add() }
        Item { Layout.fillWidth: true }
        Hint { text: qsTr("webcam.stack_hint") }
    }
    Repeater {
        model: root.list ? root.list.rows : []
        delegate: Rectangle {
            id: row
            required property var modelData
            Layout.fillWidth: true
            implicitHeight: 38
            radius: Ui.radiusSmall
            color: modelData.chosen ? Skin.c.accentSoft : rowHover.hovered ? Skin.c.cardHover : Skin.c.window
            border.width: modelData.chosen || drop.containsDrag ? 2 : 1
            border.color: modelData.chosen || drop.containsDrag ? Skin.c.accent : Skin.c.line
            HoverHandler { id: rowHover }
            TapHandler { onTapped: root.list.select(row.modelData.key) }
            DropArea {
                id: drop
                anchors.fill: parent
                onDropped: function(d) { if (d.hasUrls && root.page.dropOnLayer(row.modelData.key, d.urls)) d.acceptProposedAction() }
            }
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 4
                anchors.rightMargin: 4
                spacing: Ui.s1
                Button {
                    kind: "ghost"; small: true
                    iconName: row.modelData.visible ? "eye" : "eye-off"
                    B.ToolTip.text: qsTr("webcam.tip_eye")
                    onClicked: root.list.toggle(row.modelData.key)
                }
                Icon { name: row.modelData.icon; size: 16; color: row.modelData.visible ? Skin.c.text : Skin.c.textDim }
                Label {
                    Layout.fillWidth: true
                    text: row.modelData.label
                    elide: Text.ElideRight
                    wrapMode: Text.NoWrap
                    dim: !row.modelData.visible
                    font.weight: row.modelData.chosen ? Font.DemiBold : Font.Normal
                }
                Button {
                    kind: "ghost"; small: true; iconName: "chevron-up"
                    enabled: row.modelData.up
                    B.ToolTip.text: qsTr("webcam.tip_up")
                    onClicked: root.list.move(row.modelData.key, 1)
                }
                Button {
                    kind: "ghost"; small: true; iconName: "chevron-down"
                    enabled: row.modelData.down
                    B.ToolTip.text: qsTr("webcam.tip_down")
                    onClicked: root.list.move(row.modelData.key, -1)
                }
                Button {
                    kind: "ghost"; small: true; iconName: "x"
                    visible: row.modelData.removable
                    B.ToolTip.text: qsTr("webcam.tip_remove")
                    onClicked: root.list.remove(row.modelData.key)
                }
            }
        }
    }
    FormRow {
        label: qsTr("webcam.layout_label")
        labelWidth: 110
        Choice { Layout.fillWidth: true; variable: root.page.vars.layout_var; model: root.page.choices.layouts }
    }
}
