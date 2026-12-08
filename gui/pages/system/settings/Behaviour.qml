import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Settings > Behaviour: how the app works; each change is kept at once.
ColumnLayout {
    id: root
    property var page: null
    readonly property var part: page ? page.parts.behaviour : null
    spacing: Ui.s4

    Section {
        iconName: "cpu"
        title: qsTr("settings.behaviour_work")
        FormRow {
            label: qsTr("behaviour.scale")
            labelWidth: 280
            Choice { variable: root.part.vars.scale_var; model: root.part.scales; implicitWidth: 140 }
        }
        FormRow {
            label: qsTr("behaviour.hardware")
            labelWidth: 280
            Choice { variable: root.part.vars.hw_var; model: root.part.hwChoices; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("behaviour.decode")
            labelWidth: 280
            Choice { variable: root.part.vars.decode_var; model: root.part.decodeChoices; Layout.fillWidth: true }
        }
        Hint {
            text: root.part.decodeNote
            Layout.fillWidth: true
            Layout.leftMargin: 280 + Ui.s3
        }
        FormRow {
            label: qsTr("behaviour.existing_file")
            labelWidth: 280
            Choice { variable: root.part.vars.existing_var; model: root.part.existingChoices; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("behaviour.jobs")
            labelWidth: 280
            Choice { variable: root.part.vars.jobs_var; model: root.part.jobChoices; implicitWidth: 100 }
        }
    }

    Section {
        iconName: "sliders-horizontal"
        title: qsTr("settings.behaviour_more")
        Repeater {
            model: root.part ? root.part.checks : []
            delegate: Check {
                required property var modelData
                Layout.fillWidth: true
                text: modelData.text
                variable: root.part.vars[modelData.name]
            }
        }
    }
    StatusLine { part: root.part }
}
