import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Where the chosen layer sits, how big, how see-through, and how it moves.
ColumnLayout {
    id: root
    property var page: null
    property bool wide: true
    readonly property var ed: page.parts.editor
    spacing: Ui.s3
    Row {
        spacing: Ui.s5
        Check { text: root.ed.checkText("visible"); variable: root.ed.flag("visible") }
        Check { text: root.ed.checkText("fill"); variable: root.ed.flag("fill") }
    }
    SliderGrid { editor: root.ed; sliders: root.ed.placeSliders; wide: root.wide }
    FormRow {
        label: qsTr("webcam.motion_label")
        Choice { Layout.fillWidth: true; variable: root.ed.text("motion"); model: root.ed.choices("motion") }
    }
    Slider { Layout.fillWidth: true; label: qsTr("webcam.motion_speed"); variable: root.ed.num("motion_speed"); from: 0.1; to: 4; step: 0.1 }
    Check { text: root.ed.checkText("bounce_tint"); variable: root.ed.flag("bounce_tint") }
    Hint { Layout.fillWidth: true; text: qsTr("webcam.motion_hint") }
}
