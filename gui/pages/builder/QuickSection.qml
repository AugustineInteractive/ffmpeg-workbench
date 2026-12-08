import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// One section of Quick adjustments: its tick in the heading switches it on,
// and its settings open under it.
Rectangle {
    id: root
    property var section: null          // a quick_sections.Section
    property string title: ""
    property string iconName: ""
    default property alias content: body.data
    readonly property bool on: section ? !!section.vars.enabled.value : false
    Layout.fillWidth: true
    implicitHeight: col.implicitHeight + Ui.s3 * 2
    radius: Ui.radius
    color: Skin.c.card
    border.color: on ? Skin.c.accent : Skin.c.line
    border.width: 1
    Behavior on border.color { ColorAnimation { duration: Ui.quick } }

    ColumnLayout {
        id: col
        anchors.fill: parent
        anchors.margins: Ui.s3
        anchors.leftMargin: Ui.s4
        anchors.rightMargin: Ui.s4
        spacing: Ui.s3
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Icon { name: root.iconName; size: 16; color: root.on ? Skin.c.accent : Skin.c.textDim }
            Check {
                text: root.title
                variable: root.section ? root.section.vars.enabled : null
                font.weight: Font.DemiBold
                Layout.fillWidth: true
            }
        }
        ColumnLayout {
            id: body
            visible: root.on
            Layout.fillWidth: true
            Layout.leftMargin: Ui.s5
            spacing: Ui.s3
        }
    }
}
