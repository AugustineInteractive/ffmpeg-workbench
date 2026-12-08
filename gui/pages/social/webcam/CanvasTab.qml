import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// The whole video's size and frames a second.
ColumnLayout {
    id: root
    property var page: null
    spacing: Ui.s3
    FormRow {
        label: qsTr("webcam.canvas_label")
        Choice { variable: root.page.vars.canvas_var; model: root.page.choices.canvases }
    }
    FormRow {
        label: qsTr("webcam.fps")
        Choice { implicitWidth: 100; variable: root.page.vars.fps_var; model: root.page.choices.fps }
    }
    Hint { Layout.fillWidth: true; text: qsTr("webcam.canvas_hint") }
}
