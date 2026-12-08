import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// "What to run": a tool with its settings, or a job file (gui.kit.what_chooser).
//   WhatChooser { chooser: page.parts.tools.chooser }
ColumnLayout {
    id: root
    property var chooser: null
    readonly property bool job: chooser && chooser.sourceVar.value === "job"
    Layout.fillWidth: true
    spacing: Ui.s3
    Flow {
        Layout.fillWidth: true
        spacing: Ui.s4
        Radio { text: qsTr("automation.source_tool"); variable: root.chooser.sourceVar; value: "tool" }
        Radio { text: qsTr("automation.source_job"); variable: root.chooser.sourceVar; value: "job" }
    }
    FormRow {
        visible: !root.job
        label: qsTr("automation.tool")
        labelWidth: 150
        Choice { variable: root.chooser.toolVar; model: root.chooser.toolChoices; Layout.fillWidth: true }
    }
    FormRow {
        visible: !root.job
        label: qsTr("automation.settings")
        labelWidth: 150
        Choice {
            Layout.fillWidth: true
            variable: root.chooser.presetVar
            model: root.chooser.presetChoices
            onPressedChanged: if (pressed) root.chooser.fill_presets()
        }
    }
    FileRow { visible: root.job; box: root.chooser.jobRow; label: qsTr("automation.job_file") }
    Hint { text: root.chooser.note; visible: text !== ""; Layout.fillWidth: true }
}
