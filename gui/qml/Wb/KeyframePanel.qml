import QtQuick
import QtQuick.Layouts
import WbCore

// "Move it with keyframes" (gui.kit.keyframes.KeyframePanel): the keys in a
// table, the chosen one's values below, a key added where the preview is.
Section {
    id: root
    property var keys: null
    iconName: "diamond"
    title: qsTr("keyframes.title")
    Check { text: qsTr("keyframes.use"); variable: root.keys ? root.keys.onVar : null }
    ColumnLayout {
        Layout.fillWidth: true
        spacing: Ui.s2
        visible: root.keys && root.keys.onVar.value
        // the table
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(6, Math.max(2, (root.keys ? root.keys.rows.length : 0) + 1)) * 30 + 2
            radius: Ui.radiusSmall
            color: Skin.c.field
            border.color: Skin.c.line
            clip: true
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 1
                spacing: 0
                Row {
                    Layout.fillWidth: true
                    Repeater {
                        model: root.keys ? root.keys.fields : []
                        delegate: Text {
                            required property var modelData
                            width: (root.width - Ui.s4 * 2) / 6
                            height: 28
                            text: modelData.label
                            color: Skin.c.textDim
                            font.pixelSize: Ui.textSmall
                            font.weight: Font.DemiBold
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                            elide: Text.ElideRight
                        }
                    }
                }
                ListView {
                    id: list
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    model: root.keys ? root.keys.rows : []
                    currentIndex: root.keys ? root.keys.chosen : -1
                    delegate: Rectangle {
                        required property var modelData
                        required property int index
                        width: ListView.view.width
                        height: 28
                        color: index === list.currentIndex ? Skin.c.accentSoft : (rowArea.containsMouse ? Skin.c.cardHover : "transparent")
                        Row {
                            anchors.fill: parent
                            Repeater {
                                model: ["t", "x", "y", "scale", "angle", "opacity"]
                                delegate: Text {
                                    required property string modelData
                                    width: parent.width / 6
                                    height: 28
                                    text: parent.parent.modelData[modelData]
                                    color: Skin.c.text
                                    font.family: Ui.mono
                                    font.pixelSize: Ui.textSmall
                                    horizontalAlignment: Text.AlignHCenter
                                    verticalAlignment: Text.AlignVCenter
                                }
                            }
                        }
                        MouseArea { id: rowArea; anchors.fill: parent; hoverEnabled: true; onClicked: root.keys.choose(parent.index) }
                    }
                }
            }
        }
        RowLayout {
            spacing: Ui.s2
            Button { small: true; iconName: "plus"; text: qsTr("keyframes.add_here"); onClicked: root.keys.add_here() }
            Button { small: true; iconName: "trash-2"; text: qsTr("keyframes.remove"); onClicked: root.keys.remove() }
            Label { text: qsTr("keyframes.motion"); Layout.leftMargin: Ui.s3 }
            Choice { variable: root.keys ? root.keys.easeVar : null; model: root.keys ? root.keys.eases : [] }
        }
        GridLayout {
            Layout.fillWidth: true
            columns: 6
            columnSpacing: Ui.s2
            rowSpacing: Ui.s2
            Repeater {
                model: root.keys ? root.keys.fields : []
                delegate: RowLayout {
                    required property var modelData
                    Layout.columnSpan: 2
                    spacing: Ui.s2
                    Label { text: modelData.label; Layout.preferredWidth: 90; horizontalAlignment: Text.AlignRight }
                    Field {
                        variable: modelData.var
                        implicitWidth: 90
                        mono: true
                        onEditingFinished: root.keys.apply()
                    }
                }
            }
        }
    }
}
