import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Small buttons that put a common value into a Var (beside a Field that takes
// any value):  Chips { variable: page.vars.fps_var; model: ["10", "15", "24"] }
Flow {
    id: root
    property var variable: null
    property var model: []
    property string suffix: ""
    spacing: Ui.s1
    Layout.fillWidth: true
    Repeater {
        model: root.model
        delegate: Button {
            required property var modelData
            small: true
            text: String(modelData) + root.suffix
            kind: root.variable && String(root.variable.value) === String(modelData) ? "primary" : "normal"
            onClicked: if (root.variable) root.variable.value = modelData
        }
    }
}
