import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// One live effect on the chosen layer.
ColumnLayout {
    id: root
    property var page: null
    property bool wide: true
    readonly property var ed: page.parts.editor
    spacing: Ui.s3
    Label { text: qsTr("webcam.effects_hint") }
    GridLayout {
        Layout.fillWidth: true
        columns: root.wide ? 3 : 2
        rowSpacing: 2
        Repeater {
            model: root.ed.choices("effect")
            delegate: Radio {
                required property var modelData
                Layout.fillWidth: true
                text: modelData.text
                value: modelData.value
                variable: root.ed.text("effect")
            }
        }
    }
}
