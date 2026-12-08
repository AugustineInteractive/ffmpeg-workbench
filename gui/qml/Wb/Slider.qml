import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore

// A labelled slider bound to a Var, its value shown beside it.
//   Slider { label: qsTr("replacer.new_audio_volume"); variable: v; from: 0; to: 2; step: 0.05 }
Item {
    id: root
    property var variable: null
    property string label: ""
    property real from: 0
    property real to: 100
    property real step: 1
    property int decimals: step >= 1 ? 0 : (step >= 0.1 ? 1 : 2)
    property string suffix: ""
    property alias slider: s
    implicitWidth: 320
    implicitHeight: col.implicitHeight

    ColumnLayout {
        id: col
        anchors.left: parent.left
        anchors.right: parent.right
        spacing: 2
        RowLayout {
            Layout.fillWidth: true
            visible: root.label !== ""
            Label { text: root.label; Layout.fillWidth: true; elide: Text.ElideRight; wrapMode: Text.NoWrap }
            Text {
                text: Number(s.value).toFixed(root.decimals) + root.suffix
                color: Skin.c.accent
                font.pixelSize: Ui.text
                font.family: Ui.mono
            }
        }
        B.Slider {
            id: s
            Layout.fillWidth: true
            from: root.from
            to: root.to
            stepSize: root.step
            snapMode: B.Slider.SnapAlways
            value: root.variable ? Number(root.variable.value) : 0
            onMoved: if (root.variable) root.variable.value = Number(value.toFixed(root.decimals + 2))
            hoverEnabled: true
            implicitHeight: 24
            background: Rectangle {
                x: s.leftPadding
                y: s.topPadding + s.availableHeight / 2 - height / 2
                width: s.availableWidth
                height: 4
                radius: 2
                color: Skin.c.line
                Rectangle {
                    width: s.visualPosition * parent.width
                    height: parent.height
                    radius: 2
                    color: s.enabled ? Skin.c.accent : Skin.c.textDim
                }
            }
            handle: Rectangle {
                x: s.leftPadding + s.visualPosition * (s.availableWidth - width)
                y: s.topPadding + s.availableHeight / 2 - height / 2
                width: 16; height: 16; radius: 8
                color: s.pressed ? Skin.c.accentPress : Skin.c.text
                border.width: s.visualFocus ? 3 : 0
                border.color: Skin.c.focus
                scale: s.hovered || s.pressed ? 1.15 : 1
                Behavior on scale { NumberAnimation { duration: Ui.quick } }
            }
        }
    }
}
