import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// A box to type in, with a list to choose from beside it (Tk's editable drop-down).
//   PickField { variable: page.vars.lang_var; model: page.languageChoices; onChosen: ... }
RowLayout {
    id: root
    property var variable: null
    property var model: []
    property alias field: box
    property string tip: qsTr("tracks.pick_language")
    signal chosen()
    signal finished()
    spacing: 2
    Field {
        id: box
        variable: root.variable
        Layout.fillWidth: true
        onEditingFinished: root.finished()
    }
    Button {
        kind: "ghost"; small: true; iconName: "chevron-down"
        B.ToolTip.text: root.tip
        onClicked: list.open()
        B.Popup {
            id: list
            y: parent.height + 4
            x: parent.width - width
            width: 260
            implicitHeight: Math.min(view.contentHeight + 8, 320)
            padding: 4
            background: Rectangle { radius: Ui.radiusSmall; color: Skin.c.raised; border.color: Skin.c.lineStrong }
            contentItem: ListView {
                id: view
                clip: true
                model: root.model
                boundsBehavior: Flickable.StopAtBounds
                B.ScrollIndicator.vertical: B.ScrollIndicator {}
                delegate: B.ItemDelegate {
                    id: d
                    required property var modelData
                    width: ListView.view.width
                    height: 30
                    contentItem: Text {
                        text: d.modelData
                        color: Skin.c.text
                        font.pixelSize: Ui.text
                        verticalAlignment: Text.AlignVCenter
                        elide: Text.ElideRight
                    }
                    background: Rectangle { radius: Ui.radiusSmall - 2; color: d.hovered ? Skin.c.accentSoft : "transparent" }
                    onClicked: {
                        if (root.variable) root.variable.value = d.modelData
                        list.close()
                        root.chosen()
                    }
                }
            }
        }
    }
}
