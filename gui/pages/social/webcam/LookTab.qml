import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// The chosen layer's look: mirror, auto-framing, low light, turning, colour.
ColumnLayout {
    id: root
    property var page: null
    property bool wide: true
    readonly property var ed: page.parts.editor
    spacing: Ui.s3
    GridLayout {
        Layout.fillWidth: true
        columns: root.wide ? 2 : 1
        Repeater {
            model: ["mirror", "follow_face", "low_light", "flip"]
            delegate: Check { required property string modelData; Layout.fillWidth: true; text: root.ed.checkText(modelData); variable: root.ed.flag(modelData) }
        }
    }
    FormRow {
        label: qsTr("webcam.rotate_label")
        Choice { variable: root.ed.text("rotate"); model: root.ed.choices("rotate") }
    }
    SliderGrid { editor: root.ed; sliders: root.ed.lookSliders; wide: root.wide }
    Button { text: qsTr("webcam.reset_look"); iconName: "rotate-ccw"; onClicked: root.ed.reset_look() }
}
