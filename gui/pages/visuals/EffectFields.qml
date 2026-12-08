import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Dialogs
import QtQuick.Layouts
import WbCore
import Wb

// The settings of one of Special Effects' own effects, drawn from its list of
// fields (gui/pages/visuals/effects/base.py: spin, time, text, combo, check,
// colour, radio).
ColumnLayout {
    id: root
    property var fields: []
    property int labelWidth: 230
    spacing: Ui.s2
    Layout.fillWidth: true

    Repeater {
        model: root.fields
        delegate: Loader {
            id: row
            required property var modelData
            Layout.fillWidth: true
            sourceComponent: modelData.kind === "check" ? checkRow : labelled
            Component {
                id: checkRow
                Check { text: row.modelData.label; variable: row.modelData.var }
            }
            Component {
                id: labelled
                FormRow {
                    label: row.modelData.label
                    labelWidth: root.labelWidth
                    Loader {
                        Layout.fillWidth: row.modelData.kind === "text" && row.modelData.wide
                            || row.modelData.kind === "combo"
                        // a drop-down's room for its longest choice (a Loader doesn't pass it on)
                        Layout.minimumWidth: item && item.need !== undefined ? item.need : 0
                        sourceComponent: ({
                            spin: spin, time: time, text: text, combo: combo,
                            colour: colour, radio: radio
                        })[row.modelData.kind]
                    }
                    Hint {
                        text: row.modelData.hint || ""
                        visible: text !== ""
                        Layout.fillWidth: true
                    }
                    Item { Layout.fillWidth: !(row.modelData.kind === "text" && row.modelData.wide) && row.modelData.kind !== "combo" && !row.modelData.hint }
                }
            }
            Component {
                id: spin
                RowLayout {
                    spacing: 2
                    function nudge(d) {
                        var f = row.modelData, v = parseFloat(String(f.var.value).replace(",", "."))
                        if (isNaN(v)) v = f.lo
                        v = Math.max(f.lo, Math.min(f.hi, v + d * f.step))
                        var digits = f.step >= 1 ? 0 : (f.step >= 0.1 ? 1 : 2)
                        f.var.value = v.toFixed(digits)
                    }
                    Field { variable: row.modelData.var; mono: true; implicitWidth: 90 }
                    Button { kind: "ghost"; small: true; iconName: "minus"; onClicked: parent.nudge(-1) }
                    Button { kind: "ghost"; small: true; iconName: "plus"; onClicked: parent.nudge(1) }
                }
            }
            Component { id: time; MomentField { moment: row.modelData.moment; fieldWidth: 90 } }
            Component { id: text; Field { variable: row.modelData.var; implicitWidth: 120 } }
            Component { id: combo; Choice { variable: row.modelData.var; model: row.modelData.choices } }
            Component {
                id: colour
                RowLayout {
                    spacing: Ui.s2
                    Rectangle {
                        width: 26; height: 26; radius: 6
                        color: {
                            var c = String(row.modelData.var.value).trim()
                            return /^#?[0-9a-fA-F]{6}$/.test(c) ? (c[0] === "#" ? c : "#" + c) : "transparent"
                        }
                        border.color: Skin.c.lineStrong
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: dialog.open() }
                    }
                    Field { variable: row.modelData.var; mono: true; implicitWidth: 110 }
                    ColorDialog {
                        id: dialog
                        onAccepted: {
                            var hex = String(selectedColor).toUpperCase().slice(1, 7)
                            var had = String(row.modelData.var.value).trim()
                            row.modelData.var.value = had.startsWith("#") ? "#" + hex : hex
                        }
                    }
                }
            }
            Component {
                id: radio
                RowLayout {
                    spacing: Ui.s3
                    Repeater {
                        model: row.modelData.options
                        delegate: Radio {
                            required property var modelData
                            text: modelData.text
                            value: modelData.value
                            variable: row.modelData.var
                        }
                    }
                    Field { variable: row.modelData.extra; mono: true; implicitWidth: 80 }
                }
            }
        }
    }
}
