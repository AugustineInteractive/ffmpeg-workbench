import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Taking out the chosen layer's background (a green screen, or AI), what goes
// behind, and matching the light of the layer underneath.
ColumnLayout {
    id: root
    property var page: null
    property bool wide: true
    readonly property var ed: page.parts.editor
    readonly property bool keyed: root.ed.text("cutout").value !== "none"
    spacing: Ui.s3
    FormRow {
        label: qsTr("webcam.take_out")
        Choice { Layout.fillWidth: true; variable: root.ed.text("cutout"); model: root.ed.choices("cutout") }
    }
    FormRow {
        label: qsTr("webcam.screen_colour")
        ColourButton { colour: root.ed.keyColour }
    }
    Slider { Layout.fillWidth: true; label: qsTr("webcam.key_range"); variable: root.ed.num("key_range"); from: 0.05; to: 1; step: 0.05 }
    FormRow {
        label: qsTr("webcam.behind")
        Choice { Layout.fillWidth: true; variable: root.ed.text("behind"); model: root.ed.choices("behind") }
    }
    Slider { Layout.fillWidth: true; label: qsTr("webcam.match_scene"); variable: root.ed.num("match_scene"); from: 0; to: 1; step: 0.05 }
    Hint { Layout.fillWidth: true; text: qsTr("webcam.match_hint") }
}
