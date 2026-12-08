import QtQuick
import QtQuick.Layouts
import WbCore

// How the video is encoded (gui.kit.encoder.EncoderBox).
//   EncoderBox { encoder: page.parts.encoder }
ColumnLayout {
    id: root
    property var encoder: null
    Layout.fillWidth: true
    spacing: Ui.s3
    GridLayout {
        Layout.fillWidth: true
        columns: root.width < 720 ? 1 : 2
        columnSpacing: Ui.s4
        rowSpacing: Ui.s3
        ColumnLayout {
            Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 4
            Label { text: qsTr("encoder.codec"); dim: true }
            Choice { Layout.fillWidth: true; variable: (root.encoder ? root.encoder.vars.codec : null); model: (root.encoder ? root.encoder.codecChoices : null) }
        }
        ColumnLayout {
            Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 4
            Label { text: qsTr("encoder.quality"); dim: true }
            Choice { Layout.fillWidth: true; variable: (root.encoder ? root.encoder.vars.quality : null); model: (root.encoder ? root.encoder.qualityChoices : null) }
        }
        ColumnLayout {
            Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 4
            Label { text: qsTr("encoder.speed"); dim: true }
            Choice { Layout.fillWidth: true; variable: (root.encoder ? root.encoder.vars.speed : null); model: (root.encoder ? root.encoder.speedChoices : null) }
        }
        ColumnLayout {
            Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 4
            Label { text: qsTr("encoder.hardware"); dim: true }
            Choice { Layout.fillWidth: true; variable: (root.encoder ? root.encoder.vars.hw : null); model: (root.encoder ? root.encoder.hwChoices : null) }
        }
    }
    Check {
        visible: (root.encoder ? root.encoder.showTenBit : false)
        text: qsTr("encoder.ten_bit")
        variable: (root.encoder ? root.encoder.vars.tenBit : null)
    }
    RowLayout {
        spacing: Ui.s2
        visible: (root.encoder ? root.encoder.status : "") !== ""
        Icon { name: "cpu"; size: 14; color: Skin.c.textDim }
        Hint { text: (root.encoder ? root.encoder.status : ""); Layout.fillWidth: true }
    }
}
