import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Watch Folder: every new file in a folder processed automatically, while the app is open.
PageView {
    id: root
    subtitle: qsTr("watch.subtitle")

    Section {
        iconName: "wand-sparkles"
        title: qsTr("automation.what_to_run")
        WhatChooser { chooser: page.parts.chooser }
    }

    Section {
        iconName: "folder-search"
        title: qsTr("watch.folder_section")
        FileRow { box: page.parts.watch_dir_var_box; label: qsTr("watch.folder") }
        FormRow {
            label: qsTr("batch.folder_types")
            labelWidth: 150
            Field { variable: page.vars.types_var; implicitWidth: 220 }
            Hint { text: qsTr("watch.types_hint"); Layout.fillWidth: true }
        }
        Check { text: qsTr("watch.include_existing"); variable: page.vars.existing_var; Layout.fillWidth: true }
    }

    Section {
        iconName: "folder-output"
        title: qsTr("common.output")
        FileRow { box: page.parts.out_dir_var_box; label: qsTr("common.output_folder") }
        FormRow {
            label: qsTr("automation.name_pattern")
            labelWidth: 150
            Field { variable: page.vars.pattern_var; Layout.fillWidth: true; mono: true }
        }
        Hint { text: qsTr("automation.pattern_hint"); Layout.fillWidth: true }
        Check { text: page.moveText; variable: page.vars.move_done_var; Layout.fillWidth: true }
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: Ui.s3
        Button {
            kind: page.active ? "danger" : "primary"
            iconName: page.active ? "square" : "eye"
            text: page.active ? qsTr("watch.stop") : qsTr("watch.start")
            implicitHeight: 44
            onClicked: page.toggle()
        }
        Notice { text: page.status; tone: page.active ? "ok" : ""; iconName: page.active ? "eye" : "eye-off" }
    }

    Section {
        iconName: "list-checks"
        title: qsTr("watch.done_section")
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 220
            radius: Ui.radiusSmall
            color: Skin.c.console
            border.color: Skin.c.line
            ListView {
                id: list
                anchors.fill: parent
                anchors.margins: Ui.s2
                clip: true
                model: page.rows
                boundsBehavior: Flickable.StopAtBounds
                B.ScrollBar.vertical: B.ScrollBar {}
                onCountChanged: positionViewAtEnd()
                delegate: Text {
                    required property var modelData
                    width: ListView.view.width
                    text: modelData
                    color: Skin.c.consoleText
                    font.family: Ui.mono
                    font.pixelSize: Ui.textSmall
                    elide: Text.ElideRight
                }
            }
        }
    }
}
