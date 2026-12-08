import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// One block of the tab in the editor: drag it to move it, click it to set it
// up (the settings show on the right); copy and remove beside it.
Item {
    id: slot
    readonly property bool isCard: true
    property var block: null
    property var editor: null
    property Item dragParent: null
    property bool chosen: false
    property bool lineAbove: false
    implicitHeight: 56

    Rectangle {
        // where a dragged block would land: above this one
        visible: slot.lineAbove
        width: parent.width
        height: 3
        radius: 2
        y: -Ui.s1 - 1
        color: Skin.c.accent
    }

    Rectangle {
        id: card
        width: slot.width
        height: slot.height
        radius: Ui.radius
        color: slot.chosen ? Skin.c.accentSoft : (grab.containsMouse ? Skin.c.cardHover : Skin.c.card)
        border.color: slot.chosen || grab.drag.active ? Skin.c.accent : Skin.c.line
        border.width: slot.chosen ? 2 : 1
        opacity: grab.drag.active ? 0.92 : 1
        Dragger {
            id: grab
            anchors.fill: parent
            target: card
            floatOver: slot.dragParent
            onMoved: slot.dragParent.hover(card)
            onDropped: slot.dragParent.release(card, "", slot.block.uid)
            onClicked: slot.editor.select(slot.block.uid)
        }
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: Ui.s3
            anchors.rightMargin: Ui.s2
            spacing: Ui.s3
            Icon { name: "grip-vertical"; size: 16; color: Skin.c.textDim }
            Rectangle {
                width: 30; height: 30; radius: 8
                color: Skin.c.accentSoft
                Icon { anchors.centerIn: parent; name: slot.editor && slot.block ? slot.editor.icon(slot.block.kind) : ""; size: 16; color: Skin.c.accent }
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 0
                Label {
                    text: slot.block ? slot.block.heading : ""
                    font.weight: Font.DemiBold
                    elide: Text.ElideRight
                    wrapMode: Text.NoWrap
                    Layout.fillWidth: true
                }
                Hint {
                    text: !slot.block ? "" : slot.block.heading !== slot.block.kindTitle ? slot.block.kindTitle : slot.block.summary
                    elide: Text.ElideRight
                    wrapMode: Text.NoWrap
                    Layout.fillWidth: true
                }
            }
            Button {
                small: true; kind: "ghost"; iconName: "arrow-up"
                visible: slot.width > 420
                B.ToolTip.text: qsTr("builder.tip_up")
                Accessible.name: B.ToolTip.text
                onClicked: slot.editor.nudge(slot.block.uid, -1)
            }
            Button {
                small: true; kind: "ghost"; iconName: "arrow-down"
                visible: slot.width > 420
                B.ToolTip.text: qsTr("builder.tip_down")
                Accessible.name: B.ToolTip.text
                onClicked: slot.editor.nudge(slot.block.uid, 1)
            }
            Button {
                small: true; kind: "ghost"; iconName: "copy"
                B.ToolTip.text: qsTr("custom.tip_copy")
                Accessible.name: B.ToolTip.text
                onClicked: slot.editor.copy(slot.block.uid)
            }
            Button {
                small: true; kind: "ghost"; iconName: "trash-2"
                B.ToolTip.text: qsTr("custom.tip_remove")
                Accessible.name: B.ToolTip.text
                onClicked: slot.editor.remove(slot.block.uid)
            }
        }
    }
}
