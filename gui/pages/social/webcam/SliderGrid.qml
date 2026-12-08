import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// The chosen layer's sliders, two to a row: model is a list of
// {key, text, lo, hi, step} (editor.lookSliders...).
GridLayout {
    id: root
    property var editor: null
    property var sliders: []
    property bool wide: true
    Layout.fillWidth: true
    columns: wide ? 2 : 1
    columnSpacing: Ui.s5
    rowSpacing: Ui.s2
    Repeater {
        model: root.sliders
        delegate: Slider {
            required property var modelData
            Layout.fillWidth: true
            label: modelData.text
            variable: root.editor.num(modelData.key)
            from: modelData.lo
            to: modelData.hi
            step: modelData.step
        }
    }
}
