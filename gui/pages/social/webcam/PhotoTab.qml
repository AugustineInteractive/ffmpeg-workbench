import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// How photos are taken: format, quality, a timer, bursts, a photo-booth strip.
ColumnLayout {
    id: root
    property var page: null
    readonly property var ph: page.parts.photos
    spacing: Ui.s3
    FormRow {
        label: qsTr("webcam.photo_format_label")
        Choice { variable: root.ph.vars.format; model: root.ph.formatChoices }
    }
    Slider { Layout.fillWidth: true; label: qsTr("webcam.quality"); variable: root.ph.vars.quality; from: 60; to: 100; step: 1 }
    FormRow {
        label: qsTr("webcam.timer")
        Choice { implicitWidth: 90; variable: root.ph.vars.timer; model: root.ph.timerChoices }
    }
    Slider { Layout.fillWidth: true; label: qsTr("webcam.burst"); variable: root.ph.vars.burst; from: 1; to: 10; step: 1 }
    Check { text: qsTr("webcam.strip_photo"); variable: root.ph.vars.strip }
    Check { text: qsTr("webcam.flash"); variable: root.ph.vars.flash }
}
