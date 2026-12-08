import QtQuick
import QtQuick.Layouts
import WbCore

// A card holding a group of settings, with an optional title (Tk's LabelFrame).
Rectangle {
    id: root
    property string title: ""
    property string iconName: ""
    property string hint: ""
    default property alias content: body.data
    property alias spacing: body.spacing
    Layout.fillWidth: true
    implicitWidth: 400
    implicitHeight: col.implicitHeight + Ui.s4 * 2
    radius: Ui.radius
    color: Skin.c.card
    border.color: Skin.c.line
    border.width: 1

    ColumnLayout {
        id: col
        anchors.fill: parent
        anchors.margins: Ui.s4
        spacing: Ui.s3
        RowLayout {
            visible: root.title !== ""
            spacing: Ui.s2
            Layout.fillWidth: true
            Icon { name: root.iconName; size: 16; color: Skin.c.accent }
            Heading {
                text: root.title
                font.pixelSize: Ui.text
                Layout.fillWidth: true
            }
        }
        Hint { visible: root.hint !== ""; text: root.hint; Layout.fillWidth: true }
        ColumnLayout {
            id: body
            Layout.fillWidth: true
            spacing: Ui.s3
        }
    }
}
