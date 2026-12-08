import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Face stickers and reactions that follow every face, your own sticker,
// beauty, and replacing a face in this layer with the camera's.
ColumnLayout {
    id: root
    property var page: null
    property bool wide: true
    readonly property var ed: page.parts.editor
    spacing: Ui.s3
    Heading { text: qsTr("webcam.stickers"); font.pixelSize: Ui.text }
    GridLayout {
        Layout.fillWidth: true
        columns: root.wide ? 4 : 2
        rowSpacing: 2
        Repeater {
            model: root.ed.stickerChoices
            delegate: Check { required property var modelData; Layout.fillWidth: true; text: modelData.text; variable: root.ed.sticker(modelData.value) }
        }
    }
    Heading { text: qsTr("webcam.reactions"); font.pixelSize: Ui.text }
    GridLayout {
        Layout.fillWidth: true
        columns: root.wide ? 3 : 2
        rowSpacing: 2
        Repeater {
            model: root.ed.reactionChoices
            delegate: Check { required property var modelData; Layout.fillWidth: true; text: modelData.text; variable: root.ed.reaction(modelData.value) }
        }
    }
    Heading { text: qsTr("webcam.my_sticker"); font.pixelSize: Ui.text }
    Flow {
        Layout.fillWidth: true
        spacing: Ui.s2
        Field { variable: root.ed.customPath; implicitWidth: 280 }
        Button { iconName: "folder-open"; onClicked: root.ed.browse_sticker() }
        Choice { variable: root.ed.customAnchor; model: root.ed.anchorChoices }
        Slider { width: 200; variable: root.ed.customSize; from: 0.5; to: 6; step: 0.1; label: qsTr("webcam.size") }
    }
    Check { text: root.ed.checkText("beauty"); variable: root.ed.flag("beauty") }
    SliderGrid { editor: root.ed; sliders: root.ed.beautySliders; wide: root.wide; enabled: root.ed.flag("beauty").value; opacity: enabled ? 1 : 0.5 }
    Check { text: root.ed.checkText("replace_face"); variable: root.ed.flag("replace_face") }
    Button { text: qsTr("webcam.pick_face"); iconName: "pointer"; onClicked: root.ed.pick_face() }
}
