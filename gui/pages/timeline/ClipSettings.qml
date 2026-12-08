import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// The chosen clip's settings (gui/pages/timeline/inspector.py): only what fits
// it.  A number goes into the clip when its box is left or Enter is pressed.
Section {
    id: root
    property var page: null
    readonly property var clip: page ? page.parts.inspector : null
    readonly property int labelWidth: 150
    iconName: "sliders-horizontal"
    title: qsTr("timeline.clip")
    spacing: Ui.s2

    component Numbers: GridLayout {
        property var rows: []
        Layout.fillWidth: true
        columns: width >= 640 ? 2 : 1
        columnSpacing: Ui.s5
        rowSpacing: Ui.s2
        Repeater {
            model: parent.rows
            delegate: FormRow {
                required property var modelData
                label: modelData.label
                labelWidth: root.labelWidth
                Field {
                    variable: modelData.var
                    mono: true
                    Layout.fillWidth: true
                    Layout.maximumWidth: 140
                    onEditingFinished: root.clip.apply(modelData.attr)
                }
            }
        }
    }

    Text {
        Layout.fillWidth: true
        text: root.clip ? root.clip.title : ""
        color: root.clip && root.clip.kind !== "" ? Skin.c.text : Skin.c.textDim
        font.pixelSize: Ui.text
        font.weight: root.clip && root.clip.kind !== "" ? Font.DemiBold : Font.Normal
        elide: Text.ElideMiddle
    }

    Numbers { rows: root.clip ? root.clip.timing : [] }

    // the words and their look
    ColumnLayout {
        Layout.fillWidth: true
        spacing: Ui.s2
        visible: root.clip && root.clip.kind === "text"
        FormRow {
            label: qsTr("timeline.field.text")
            labelWidth: root.labelWidth
            B.TextArea {
                id: words
                Layout.fillWidth: true
                Layout.preferredHeight: 64
                text: root.clip ? root.clip.words : ""
                wrapMode: TextEdit.Wrap
                color: Skin.c.fieldText
                font.pixelSize: Ui.text
                selectByMouse: true
                background: Rectangle {
                    radius: Ui.radiusSmall
                    color: Skin.c.field
                    border.width: words.activeFocus ? 2 : 1
                    border.color: words.activeFocus ? Skin.c.focus : Skin.c.line
                }
                onEditingFinished: root.clip.setWords(text)
            }
        }
        FormRow {
            label: qsTr("timeline.field.font")
            labelWidth: root.labelWidth
            Choice { variable: root.clip ? root.clip.fontVar : null; model: root.clip ? root.clip.fonts : []; Layout.fillWidth: true; implicitWidth: 120 }
        }
        FormRow {
            label: qsTr("fxlab.params.colour")
            labelWidth: root.labelWidth
            ColourButton { colour: root.clip ? root.clip.colour : null }
        }
    }

    Numbers { rows: root.clip ? root.clip.place : [] }

    // an effect, and its own settings
    ColumnLayout {
        Layout.fillWidth: true
        spacing: Ui.s2
        visible: root.clip && root.clip.hasEffect
        FormRow {
            label: qsTr("timeline.field.effect")
            labelWidth: root.labelWidth
            Choice { variable: root.clip ? root.clip.effectVar : null; model: root.clip ? root.clip.effects : []; Layout.fillWidth: true; implicitWidth: 120 }
        }
        Repeater {
            model: root.clip ? root.clip.params : []
            delegate: FormRow {
                id: param
                required property var modelData
                label: modelData.label
                labelWidth: root.labelWidth
                Loader {
                    Layout.fillWidth: true
                    sourceComponent: param.modelData.kind === "colour" ? colourParam
                                   : param.modelData.kind === "choice" ? choiceParam : numberParam
                    Component {
                        id: colourParam
                        ColourButton { colour: param.modelData.colour }
                    }
                    Component {
                        id: choiceParam
                        Choice { variable: param.modelData.var; model: param.modelData.choices }
                    }
                    Component {
                        id: numberParam
                        RowLayout {
                            spacing: Ui.s2
                            Slider {
                                id: slider
                                Layout.fillWidth: true
                                variable: param.modelData.var
                                from: param.modelData.lo; to: param.modelData.hi; step: param.modelData.step
                                implicitWidth: 160
                            }
                            Text {
                                text: Number(param.modelData.var.value).toFixed(slider.decimals)
                                color: Skin.c.accent
                                font.family: Ui.mono
                                font.pixelSize: Ui.textSmall
                                Layout.preferredWidth: 44
                            }
                        }
                    }
                }
            }
        }
    }
}
