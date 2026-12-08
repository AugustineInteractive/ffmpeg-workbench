import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// One stage of a sound chain: a card with a title and an on/off switch; its
// settings fade when it's off.
//   Stage { title: qsTr("dynamics.1_noise_gate"); iconName: "door-open"; on: page.vars["switches[gate_on]"] ... }
Rectangle {
    id: root
    property string title: ""
    property string iconName: ""
    property string hint: ""
    property var on: null              // a BooleanVar (null: always on, no switch)
    readonly property bool active: on ? !!on.value : true
    default property alias content: body.data
    Layout.fillWidth: true
    implicitWidth: 400
    implicitHeight: col.implicitHeight + Ui.s4 * 2
    radius: Ui.radius
    color: Skin.c.card
    border.color: active && on ? Skin.c.accentSoft : Skin.c.line
    border.width: 1

    ColumnLayout {
        id: col
        anchors.fill: parent
        anchors.margins: Ui.s4
        spacing: Ui.s3
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Icon { name: root.iconName; size: 16; color: root.active ? Skin.c.accent : Skin.c.textDim }
            Heading { text: root.title; font.pixelSize: Ui.text; Layout.fillWidth: true; color: root.active ? Skin.c.text : Skin.c.textDim }
            B.Switch {
                id: sw
                visible: root.on !== null
                checked: root.active
                onToggled: if (root.on) root.on.value = checked
                Accessible.name: root.title
                hoverEnabled: true
                padding: 0
                implicitWidth: 38
                implicitHeight: 22
                indicator: Rectangle {
                    implicitWidth: 38; implicitHeight: 22; radius: 11
                    x: 0; y: (sw.height - height) / 2
                    color: sw.checked ? Skin.c.accent : Skin.c.field
                    border.color: sw.visualFocus ? Skin.c.focus : (sw.checked ? Skin.c.accent : Skin.c.lineStrong)
                    border.width: sw.visualFocus ? 2 : 1
                    Behavior on color { ColorAnimation { duration: Ui.quick } }
                    Rectangle {
                        width: 16; height: 16; radius: 8
                        y: 3
                        x: sw.checked ? parent.width - width - 3 : 3
                        color: sw.checked ? Skin.c.textOnAccent : Skin.c.textDim
                        Behavior on x { NumberAnimation { duration: Ui.quick } }
                    }
                }
                contentItem: Item {}
            }
        }
        ColumnLayout {
            id: body
            Layout.fillWidth: true
            spacing: Ui.s3
            enabled: root.active
            opacity: root.active ? 1 : 0.45
            Behavior on opacity { NumberAnimation { duration: Ui.quick } }
        }
        Hint { visible: root.hint !== ""; text: root.hint; Layout.fillWidth: true }
    }
}
