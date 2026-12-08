import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// What the chosen layer shows: a camera, video(s), a picture, or nothing.
ColumnLayout {
    id: root
    property var page: null
    readonly property var src: page.parts.source_panel
    spacing: Ui.s3
    FormRow {
        label: qsTr("webcam.shows")
        Choice { variable: root.src.vars.kind; model: root.src.kindChoices }
    }
    FormRow {
        visible: root.src.kindCode === "camera"
        label: qsTr("webcam.camera")
        Choice { Layout.fillWidth: true; variable: root.src.vars.camera; model: root.src.cameraChoices }
    }
    FormRow {
        visible: root.src.kindCode === "camera"
        label: qsTr("webcam.camera_size")
        Choice { variable: root.src.vars.size; model: root.src.sizeChoices }
        Choice { implicitWidth: 90; variable: root.src.vars.fps; model: root.src.fpsChoices }
    }
    Hint {
        Layout.fillWidth: true
        visible: root.src.kindCode === "camera" && root.src.usbHint !== ""
        text: root.src.usbHint
        color: Skin.c.warn
    }
    FormRow {
        visible: root.src.kindCode === "video" || root.src.kindCode === "picture"
        label: qsTr("webcam.files")
        Button { text: qsTr("webcam.choose_files"); iconName: "folder-open"; onClicked: root.src.choose() }
        Check { visible: root.src.kindCode === "video"; text: qsTr("webcam.loop"); variable: root.src.vars.loop }
    }
    Hint {
        Layout.fillWidth: true
        visible: root.src.kindCode === "video" || root.src.kindCode === "picture"
        text: root.src.filesText
    }
    Hint { Layout.fillWidth: true; visible: root.src.kindCode === "off"; text: qsTr("webcam.empty_hint") }
}
