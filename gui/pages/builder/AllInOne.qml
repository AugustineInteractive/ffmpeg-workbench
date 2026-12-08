import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// The All-in-One Builder: any tools lined up as steps, rendered in one go.
// A step's tool opens over the page (StepPanel) to be set up.
Item {
    id: root
    property var page: null
    function openChooser() { chooser.menu = page.addMenu(); chooser.open() }

    PageView {
        id: view
        anchors.fill: parent
        page: root.page
        subtitle: qsTr("builder.subtitle")

        Section {
            FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        }

        Section {
            iconName: "layers"
            title: qsTr("builder.steps")
            Hint {
                visible: root.page ? root.page.stepRows.length === 0 : false
                text: qsTr("builder.empty_over")
                Layout.fillWidth: true
                font.pixelSize: Ui.text
            }
            Repeater {
                model: root.page ? page.stepRows : []
                delegate: StepRow {
                    required property var modelData
                    step: modelData
                    count: root.page ? page.stepRows.length : 0
                    page: root.page
                }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: Ui.s2
                Button {
                    kind: "primary"
                    iconName: "plus"
                    text: qsTr("builder.add_step")
                    onClicked: root.openChooser()
                }
                Item { Layout.fillWidth: true }
                Button { iconName: "folder-open"; text: qsTr("builder.open_recipe"); onClicked: page.openRecipe() }
                Button { iconName: "save"; text: qsTr("builder.save_recipe"); onClicked: page.saveRecipe() }
            }
        }

        RowLayout {
            visible: page.planText !== ""
            Layout.fillWidth: true
            spacing: Ui.s2
            Icon {
                name: page.planTone === "ok" ? "circle-check" : "info"
                size: 16
                color: page.planTone === "ok" ? Skin.c.ok : Skin.c.textDim
            }
            Label {
                text: page.planText
                dim: page.planTone !== "ok"
                Layout.fillWidth: true
            }
        }

        OutputSection {
            encoder: page.formatNote === "" ? page.parts.encoder : null
            box: page.parts.out_row
            Hint { visible: page.formatNote !== ""; text: page.formatNote; Layout.fillWidth: true }
        }

        RenderButton { page: root.page; text: qsTr("builder.render"); iconName: "zap" }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button {
                kind: "ghost"
                iconName: page.commandsShown ? "chevron-down" : "chevron-right"
                text: page.commandsShown ? qsTr("builder.hide_commands") : qsTr("builder.show_commands")
                onClicked: page.toggleCommands()
            }
            Rectangle {
                visible: page.commandsShown
                Layout.fillWidth: true
                implicitHeight: Math.min(260, commands.implicitHeight + 2)
                radius: Ui.radiusSmall
                color: Skin.c.console
                border.color: Skin.c.line
                B.ScrollView {
                    anchors.fill: parent
                    anchors.margins: 1
                    B.TextArea {
                        id: commands
                        readOnly: true
                        selectByMouse: true
                        text: page.commandsText
                        color: Skin.c.consoleText
                        font.family: Ui.mono
                        font.pixelSize: Ui.textSmall
                        wrapMode: TextEdit.Wrap
                        padding: Ui.s2
                        background: null
                    }
                }
            }
        }

        LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
    }

    StepChooser {
        id: chooser
        objectName: "stepChooser"
        onChosen: function(kind) { root.page.add(kind) }
    }

    StepPanel {
        anchors.fill: parent
        stage: root.page.parts.stage
    }
}
