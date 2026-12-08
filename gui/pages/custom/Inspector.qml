import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// The editor's right-hand side: the chosen block's settings (made from
// core/custom_fields.py), or - with no block chosen - the tab's own.
B.ScrollView {
    id: root
    property var page: null
    property var block: null
    readonly property var editor: page ? page.parts.editor : null
    readonly property var fieldList: block && editor && page.blocks ? editor.fields(block.uid) : []
    contentWidth: availableWidth
    clip: true

    function set(key, value) { root.editor.setOption(root.block.uid, key, value) }
    function indexOf(choices, value) {
        for (var i = 0; i < choices.length; ++i) if (choices[i].value === value) return i
        return -1
    }

    ColumnLayout {
        width: root.availableWidth
        spacing: Ui.s3

        Item { height: Ui.s2 }

        // ── the tab's own settings ──
        ColumnLayout {
            visible: root.block === null
            Layout.fillWidth: true
            Layout.leftMargin: Ui.s4
            Layout.rightMargin: Ui.s4
            spacing: Ui.s3
            RowLayout {
                spacing: Ui.s2
                Icon { name: "puzzle"; size: 16; color: Skin.c.accent }
                Heading { text: qsTr("custom.tab_settings"); font.pixelSize: Ui.text }
            }
            Hint { text: qsTr("custom.tab_settings_hint"); Layout.fillWidth: true }
            Label { text: qsTr("custom.rename_ask") }
            Field {
                Layout.fillWidth: true
                text: root.page ? root.page.tabName : ""
                onEditingFinished: root.editor.rename(text)
            }
            Label { text: qsTr("custom.icon_ask"); Layout.fillWidth: true }
            Field {
                implicitWidth: 90
                text: root.page ? root.page.tabIcon : ""
                onEditingFinished: root.editor.setIcon(text)
            }
            Label { text: qsTr("custom.words_ask"); Layout.fillWidth: true }
            CodeBox {
                Layout.fillWidth: true
                mono: false
                lines: 3
                text: root.page ? root.page.words : ""
                onEdited: function(text) { root.editor.setWords(text) }
            }
            Label { text: qsTr("custom.move_to") }
            Choice {
                Layout.fillWidth: true
                model: root.editor ? root.editor.sections : []
                currentIndex: root.page && root.editor ? root.indexOf(root.editor.sections, root.page.section) : -1
                onActivated: function(i) { root.editor.moveTo(root.editor.sections[i].value) }
            }
            Check {
                text: qsTr("custom.is_favourite")
                checked: root.page ? root.page.favourite : false
                onToggled: root.editor.toggleFavourite()
            }
        }

        // ── the chosen block's ──
        ColumnLayout {
            visible: root.block !== null
            Layout.fillWidth: true
            Layout.leftMargin: Ui.s4
            Layout.rightMargin: Ui.s4
            spacing: Ui.s3
            RowLayout {
                spacing: Ui.s2
                Layout.fillWidth: true
                Icon { name: root.block && root.editor ? root.editor.icon(root.block.kind) : ""; size: 16; color: Skin.c.accent }
                Heading { text: root.block ? root.block.kindTitle : ""; font.pixelSize: Ui.text; Layout.fillWidth: true }
                Button {
                    small: true; kind: "ghost"; iconName: "x"
                    Accessible.name: qsTr("btn.close")
                    onClicked: root.editor.select("")
                }
            }
            Repeater {
                model: root.fieldList
                delegate: ColumnLayout {
                    id: row
                    required property var modelData
                    Layout.fillWidth: true
                    spacing: 4
                    Label { text: row.modelData.label; visible: row.modelData.kind !== "bool"; Layout.fillWidth: true }
                    Loader {
                        Layout.fillWidth: true
                        sourceComponent: {
                            switch (row.modelData.kind) {
                            case "lines": case "code": return linesC
                            case "bool": return boolC
                            case "choice": case "ext": case "tool": case "action": return choiceC
                            case "buttons": return buttonsC
                            }
                            return textC
                        }
                        Component {
                            id: textC
                            Field {
                                text: String(row.modelData.value)
                                mono: row.modelData.kind !== "text"
                                onEditingFinished: root.set(row.modelData.key, text)
                            }
                        }
                        Component {
                            id: linesC
                            CodeBox {
                                text: String(row.modelData.value)
                                mono: row.modelData.kind === "code"
                                lines: row.modelData.kind === "code" ? 8 : 4
                                onEdited: function(text) { root.set(row.modelData.key, text) }
                            }
                        }
                        Component {
                            id: boolC
                            Check {
                                text: row.modelData.label
                                checked: !!row.modelData.value
                                onToggled: root.set(row.modelData.key, checked)
                            }
                        }
                        Component {
                            id: choiceC
                            Choice {
                                model: row.modelData.choices
                                currentIndex: root.indexOf(row.modelData.choices, row.modelData.value)
                                onActivated: function(i) { root.set(row.modelData.key, row.modelData.choices[i].value) }
                            }
                        }
                        Component {
                            id: buttonsC
                            ColumnLayout {
                                spacing: 2
                                Repeater {
                                    model: row.modelData.choices
                                    delegate: Check {
                                        required property var modelData
                                        text: modelData.text
                                        checked: row.modelData.value.indexOf(modelData.value) >= 0
                                        onToggled: {
                                            var now = []
                                            for (var i = 0; i < row.modelData.choices.length; ++i) {
                                                var v = row.modelData.choices[i].value
                                                var on = v === modelData.value ? checked : row.modelData.value.indexOf(v) >= 0
                                                if (on) now.push(v)
                                            }
                                            root.set(row.modelData.key, now)
                                        }
                                    }
                                }
                            }
                        }
                    }
                    Hint { text: row.modelData.hint; visible: text !== ""; Layout.fillWidth: true }
                }
            }
        }
        Item { height: Ui.s4 }
    }
}
