import QtQuick
import QtQuick.Layouts
import WbCore

// What becomes of surround sound, and whether it passes through untouched
// (gui.kit.sound_options.SoundOptions).
ColumnLayout {
    id: root
    property var sound: null
    Layout.fillWidth: true
    spacing: Ui.s2
    FormRow {
        label: qsTr("audio_keep.surround_label")
        Choice { variable: root.sound.surroundBox.text; model: root.sound.surroundBox.labels; Layout.fillWidth: true }
    }
    Hint { text: root.sound.found; visible: text !== ""; Layout.fillWidth: true }
    Check { visible: root.sound.offerPassthrough; text: qsTr("audio_keep.passthrough"); variable: root.sound.passVar; Layout.fillWidth: true }
}
