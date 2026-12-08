import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// A title (a name strip or caption) and a logo on the video; on the preview
// only, a framing grid and a teleprompter.
ColumnLayout {
    id: root
    property var page: null
    property bool wide: true
    readonly property var ov: page.parts.overlays
    spacing: Ui.s3
    FormRow {
        label: qsTr("webcam.title")
        labelWidth: 240
        Field { Layout.fillWidth: true; variable: root.ov.vars.title }
    }
    FormRow {
        label: qsTr("webcam.font")
        labelWidth: 240
        Choice { variable: root.ov.vars.font; model: root.ov.fontChoices }
        ColourButton { colour: root.ov.colourBox; showHex: false }
    }
    Slider { Layout.fillWidth: true; label: qsTr("webcam.text_size"); variable: root.ov.vars.size; from: 0.03; to: 0.15; step: 0.005; decimals: 3 }
    FormRow {
        label: qsTr("webcam.where")
        labelWidth: 240
        Choice { variable: root.ov.vars.place; model: root.ov.placeChoices }
        Check { text: qsTr("webcam.strip"); variable: root.ov.vars.strip }
    }
    FormRow {
        label: qsTr("webcam.logo")
        labelWidth: 240
        Field { Layout.fillWidth: true; variable: root.ov.vars.logo }
        Button { iconName: "folder-open"; onClicked: root.ov.choose_logo() }
    }
    FormRow {
        label: qsTr("webcam.logo_size")
        labelWidth: 240
        Slider { Layout.fillWidth: true; variable: root.ov.vars.logo_size; from: 0.05; to: 0.4; step: 0.01 }
        Choice { variable: root.ov.vars.logo_place; model: root.ov.placeChoices }
    }
    Heading { text: qsTr("webcam.on_preview"); font.pixelSize: Ui.text }
    Check { text: qsTr("webcam.grid"); variable: root.ov.vars.grid_on }
    Check { text: qsTr("webcam.prompter"); variable: root.ov.vars.prompter_on }
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: 110
        radius: Ui.radiusSmall
        color: Skin.c.field
        border.color: script.activeFocus ? Skin.c.focus : Skin.c.line
        B.ScrollView {
            anchors.fill: parent
            anchors.margins: 1
            B.TextArea {
                id: script
                text: String(root.ov.vars.prompter_text.value)
                onTextChanged: if (text !== String(root.ov.vars.prompter_text.value)) root.ov.vars.prompter_text.value = text
                wrapMode: TextEdit.Wrap
                color: Skin.c.fieldText
                font.pixelSize: Ui.text
                selectByMouse: true
                background: null
            }
        }
    }
    Slider { Layout.fillWidth: true; label: qsTr("webcam.prompter_speed"); variable: root.ov.vars.prompter_speed; from: 0.2; to: 4; step: 0.1 }
}
