import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// A slider with a ↺ beside it that puts back its neutral value.
//   ResetSlider { label: ...; variable: v; from: -1; to: 1; step: 0.05; neutral: 0 }
RowLayout {
    id: root
    property alias label: s.label
    property alias variable: s.variable
    property alias from: s.from
    property alias to: s.to
    property alias step: s.step
    property real neutral: 0
    spacing: Ui.s1
    Layout.fillWidth: true
    Slider { id: s; Layout.fillWidth: true }
    Button {
        kind: "ghost"; small: true
        iconName: "rotate-ccw"
        Layout.alignment: Qt.AlignBottom
        enabled: root.variable && Math.abs(Number(root.variable.value) - root.neutral) > 1e-9
        opacity: enabled ? 1 : 0.35
        onClicked: root.variable.value = root.neutral
        Accessible.name: qsTr("color_correct.btn_reset_all")
    }
}
