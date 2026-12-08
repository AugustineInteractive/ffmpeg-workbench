import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// A kind of block in the editor's palette: drag it into the tab, or click it to
// add it at the end.
Item {
    id: slot
    property string kind: ""
    property string title: ""
    property string iconName: ""
    property Item dragParent: null      // the editor
    signal added()
    implicitHeight: 34
    implicitWidth: 180

    Rectangle {
        id: chip
        width: slot.width
        height: slot.height
        radius: Ui.radiusSmall
        color: grab.containsMouse || grab.drag.active ? Skin.c.accentSoft : Skin.c.raised
        border.color: grab.drag.active ? Skin.c.accent : Skin.c.line
        opacity: grab.drag.active ? 0.92 : 1
        Row {
            anchors.verticalCenter: parent.verticalCenter
            x: Ui.s2
            spacing: Ui.s2
            Icon { name: "grip-vertical"; size: 14; color: Skin.c.textDim; anchors.verticalCenter: parent.verticalCenter }
            Icon { name: slot.iconName; size: 16; color: Skin.c.accent; anchors.verticalCenter: parent.verticalCenter }
            Text {
                text: slot.title
                color: Skin.c.text
                font.pixelSize: Ui.text
                width: slot.width - 64
                elide: Text.ElideRight
                anchors.verticalCenter: parent.verticalCenter
            }
        }
        Dragger {
            id: grab
            anchors.fill: parent
            target: chip
            floatOver: slot.dragParent
            onMoved: slot.dragParent.hover(chip)
            onDropped: slot.dragParent.release(chip, slot.kind, "")
            onClicked: slot.added()
        }
    }
}
