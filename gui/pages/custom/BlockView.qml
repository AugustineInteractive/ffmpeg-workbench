import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// One block of a custom tab, as the person uses it (gui/pages/custom/block_*.py).
Section {
    id: root
    property var block: null
    property var page: null
    title: block ? block.heading : ""
    iconName: block && page ? page.parts.editor.icon(block.kind) : ""

    Loader {
        Layout.fillWidth: true
        sourceComponent: {
            switch (root.block ? root.block.kind : "") {
            case "source": return sourceC
            case "output": return outputC
            case "time_range": return rangeC
            case "slider": return sliderC
            case "number": return numberC
            case "choice": return choiceC
            case "text": return textC
            case "check": return checkC
            case "file": return fileC
            case "tool": return toolC
            case "command": return commandC
            case "python": return pythonC
            case "preview": return previewC
            case "buttons": return buttonsC
            case "note": return noteC
            case "log": return logC
            }
            return null
        }
    }

    Component { id: sourceC; FileRow { box: root.block.box; label: root.block.label } }
    Component {
        id: outputC
        ColumnLayout {
            spacing: Ui.s3
            EncoderBox { encoder: root.block.encoderPart; Layout.fillWidth: true }
            OutputRow { box: root.block.box }
        }
    }
    Component {
        id: rangeC
        RowLayout {
            spacing: Ui.s2
            Label { text: qsTr("custom.field.start") }
            Field { variable: root.block.startVar; implicitWidth: 120; mono: true }
            Item { width: Ui.s3 }
            Label { text: qsTr("custom.field.end") }
            Field { variable: root.block.endVar; implicitWidth: 120; mono: true }
            Item { Layout.fillWidth: true }
        }
    }
    Component {
        id: sliderC
        Slider {
            label: root.block.valueName !== "" ? "{value:" + root.block.valueName + "}" : " "
            variable: root.block.variable
            from: root.block.lowest; to: root.block.highest; step: root.block.stepBy
            decimals: root.block.stepBy >= 1 ? 0 : (root.block.stepBy >= 0.1 ? 1 : 2)
        }
    }
    Component { id: numberC; RowLayout { Field { variable: root.block.variable; implicitWidth: 160; mono: true } Item { Layout.fillWidth: true } } }
    Component { id: choiceC; RowLayout { Choice { variable: root.block.variable; model: root.block.names } Item { Layout.fillWidth: true } } }
    Component { id: textC; Field { variable: root.block.variable } }
    Component { id: checkC; Check { text: root.block.heading; variable: root.block.variable } }
    Component { id: fileC; FileRow { box: root.block.box; label: qsTr("custom.field.file") } }
    Component {
        id: toolC
        RowLayout {
            spacing: Ui.s3
            Button {
                kind: root.block.ready ? "normal" : "primary"
                iconName: "settings-2"
                text: qsTr("custom.set_up_tool")
                onClicked: root.block.setUp()
            }
            Icon { name: root.block.ready ? "circle-check" : ""; size: 16; color: Skin.c.ok }
            Label {
                text: root.block.state
                dim: !root.block.ready
                Layout.fillWidth: true
            }
        }
    }
    Component {
        id: commandC
        ColumnLayout {
            spacing: Ui.s2
            Hint { text: qsTr("custom.command_hint"); Layout.fillWidth: true }
            CodeBox { variable: root.block.variable; lines: 3; Layout.fillWidth: true }
            RowLayout {
                spacing: Ui.s2
                Icon { name: root.block.ok ? "circle-check" : "circle-x"; size: 14; color: root.block.ok ? Skin.c.ok : Skin.c.bad }
                Text {
                    text: root.block.status
                    color: root.block.ok ? Skin.c.textDim : Skin.c.bad
                    font.family: Ui.mono
                    font.pixelSize: Ui.textSmall
                    wrapMode: Text.WrapAnywhere
                    Layout.fillWidth: true
                }
            }
        }
    }
    Component {
        id: pythonC
        ColumnLayout {
            spacing: Ui.s2
            Hint {
                text: root.block.hint
                color: root.block.allowed ? Skin.c.textDim : Skin.c.warn
                Layout.fillWidth: true
            }
            CodeBox { variable: root.block.variable; lines: 7; enabled: root.block.allowed; Layout.fillWidth: true }
        }
    }
    Component {
        id: previewC
        ColumnLayout {
            spacing: Ui.s2
            readonly property string shows: root.block.shows
            Preview {
                visible: parent.shows === "frame" || parent.shows === "player"
                preview: root.block.firstView
                Layout.fillWidth: true
                Layout.preferredHeight: width * 9 / 16
                Layout.maximumHeight: 340
                Layout.maximumWidth: 340 * 16 / 9
            }
            RowLayout {
                visible: parent.shows === "compare"
                spacing: Ui.s3
                Layout.fillWidth: true
                Repeater {
                    model: [root.block.firstView, root.block.secondView]
                    delegate: Item {
                        required property var modelData
                        required property int index
                        Layout.fillWidth: true
                        Layout.preferredHeight: width * 9 / 16 + 40
                        Preview { anchors.fill: parent; preview: parent.modelData }
                        Tag {
                            x: Ui.s2; y: Ui.s2
                            text: parent.index === 0 ? qsTr("preview.before") : qsTr("preview.after")
                            accent: parent.index === 1
                        }
                    }
                }
            }
            Rectangle {
                visible: parent.shows === "waveform"
                Layout.fillWidth: true
                implicitHeight: 96
                radius: Ui.radiusSmall
                color: Skin.c.console
                Canvas {
                    id: wave
                    anchors.fill: parent
                    anchors.margins: Ui.s2
                    property var levels: root.block.levels
                    property color tint: Skin.c.accent
                    onLevelsChanged: requestPaint()
                    onWidthChanged: requestPaint()
                    onPaint: {
                        var ctx = getContext("2d")
                        ctx.clearRect(0, 0, width, height)
                        if (!levels || levels.length === 0) return
                        ctx.fillStyle = tint
                        var w = width / levels.length
                        for (var i = 0; i < levels.length; ++i) {
                            var h = Math.max(1, levels[i] * height)
                            ctx.fillRect(i * w, (height - h) / 2, Math.max(1, w - 0.5), h)
                        }
                    }
                }
                Hint {
                    anchors.centerIn: parent
                    visible: !root.block.levels || root.block.levels.length === 0
                    text: qsTr("custom.preview.no_sound")
                }
            }
            Text {
                visible: parent.shows === "info"
                text: root.block.facts
                color: Skin.c.text
                font.family: Ui.mono
                font.pixelSize: Ui.textSmall + 1
                wrapMode: Text.WrapAnywhere
                Layout.fillWidth: true
            }
        }
    }
    Component {
        id: buttonsC
        Flow {
            objectName: "stepHidden"  // as a Builder step, the Builder runs it
            spacing: Ui.s2
            Repeater {
                model: root.block.buttons
                delegate: Button {
                    required property var modelData
                    kind: modelData.main ? "primary" : "normal"
                    text: modelData.text
                    onClicked: root.block.press(modelData.id)
                }
            }
        }
    }
    Component {
        id: noteC
        Label {
            text: root.block.text !== "" ? root.block.text : qsTr("custom.note_empty")
            dim: root.block.text === ""
        }
    }
    Component { id: logC; LogView { log: root.block.logPart; lines: root.block.lines } }
}
