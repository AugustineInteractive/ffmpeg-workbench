import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Settings > Defaults: what new jobs start with, where they go, what the app opens on.
ColumnLayout {
    id: root
    property var page: null
    readonly property var part: page ? page.parts.defaults : null
    spacing: Ui.s4

    Section {
        iconName: "file-cog"
        title: qsTr("advanced_settings.default_encode_section")
        hint: qsTr("adv.encoding_defaults")
        FormRow {
            label: qsTr("settings.default_crf_label")
            labelWidth: 240
            Field { variable: root.part.encoding.default_crf; implicitWidth: 90; mono: true }
        }
        FormRow {
            label: qsTr("settings.default_preset_label")
            labelWidth: 240
            Choice { variable: root.part.encoding.default_preset; model: root.part.presets; implicitWidth: 180 }
        }
        FormRow {
            label: qsTr("settings.default_audio_label")
            labelWidth: 240
            Choice { variable: root.part.encoding.default_audio_bitrate; model: root.part.audioRates; implicitWidth: 180 }
        }
    }

    Section {
        iconName: "folder-open"
        title: qsTr("settings.defaults_where")
        FileRow { box: root.part.folder; label: qsTr("adv.default_out_folder") }
        Check { text: qsTr("adv.auto_open_output"); variable: root.part.vars.auto_open_var }
        FormRow {
            label: qsTr("settings.start_the_app_on")
            labelWidth: 240
            Choice { variable: root.part.start.text; model: root.part.start.labels; Layout.fillWidth: true }
        }
    }

    RowLayout {
        spacing: Ui.s3
        Button {
            kind: "primary"
            iconName: "save"
            text: qsTr("advanced_settings.save_settings")
            onClicked: root.part.save()
        }
        StatusLine { part: root.part }
    }
}
