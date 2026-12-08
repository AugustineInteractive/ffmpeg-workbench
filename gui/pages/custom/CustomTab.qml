import QtQuick
import QtQuick.Layouts
import WbCore
import Wb
import "."

// A custom tab: the person's own page, block by block.  "Edit tab" opens the
// editor over it; a tool action's page opens over it to be set up.
Item {
    id: root
    property var page: null

    PageView {
        id: view
        anchors.fill: parent
        visible: root.page ? !root.page.editing : false
        page: root.page
        title: root.page ? root.page.tabName : ""
        subtitle: root.page ? root.page.blurb : ""
        iconName: "puzzle"
        headerExtra: [
            Button {
                objectName: "stepHidden"
                readonly property bool busy: root.page ? root.page.job.busy : false
                kind: "primary"
                iconName: busy ? "square" : "play"
                text: busy ? qsTr("btn.cancel") : qsTr("custom.button.run")
                onClicked: busy ? root.page.job.cancel() : root.page.render()
            },
            Button {
                objectName: "stepHidden"
                iconName: "pencil"
                text: qsTr("custom.edit")
                onClicked: root.page.toggleEdit()
            },
            MenuButton {
                objectName: "stepHidden"
                Accessible.name: qsTr("custom.title")
                items: root.page ? [
                    { text: root.page.favourite ? qsTr("custom.unfavourite") : qsTr("custom.favourite"),
                      icon: "star", run: function() { root.page.parts.editor.toggleFavourite() } },
                    { text: qsTr("automation.run_on_folder"), icon: "folder-sync", enabled: root.page.isStep,
                      run: function() { root.page.runOnFolder() } },
                    { text: qsTr("custom.duplicate"), icon: "copy", run: function() { root.page.parts.editor.duplicate() } },
                    { text: qsTr("custom.export"), icon: "upload", run: function() { root.page.parts.editor.exportTab() } },
                    { text: qsTr("custom.import"), icon: "download", run: function() { root.page.parts.editor.importTab() } },
                    { text: qsTr("custom.delete"), icon: "trash-2", danger: true, run: function() { root.page.parts.editor.delete() } }
                ] : []
            }
        ]

        Repeater {
            model: root.page ? root.page.blocks : []
            delegate: BlockView {
                required property var modelData
                block: modelData
                page: root.page
            }
        }
        LogView {
            visible: root.page ? root.page.ownLog : false
            Layout.fillWidth: true
            log: root.page ? root.page.log : null
            lines: 4
        }
    }

    Editor {
        anchors.fill: parent
        visible: root.page ? root.page.editing : false
        page: root.page
    }

    StepPanel {
        anchors.fill: parent
        stage: root.page ? root.page.parts.stage : null
    }
}
