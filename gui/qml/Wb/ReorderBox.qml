import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore

// "Reorder drop-down menu": a drop-down's choices in the person's own order -
// drag them, or move the chosen one up and down; the top one is chosen when the
// tool opens.  Back to the tool's own order with "Reset".
B.Popup {
    id: root
    property var choice: null          // the Choice it reorders
    property var items: []
    property int picked: 0
    parent: B.Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(460, parent ? parent.width - 80 : 460)
    modal: true
    focus: true
    padding: Ui.s5
    onAboutToShow: { items = choice.shown.slice(); picked = 0 }
    function label(v) { return typeof v === "object" ? v.text : v }
    function move(from, to) {
        if (to < 0 || to >= items.length) return
        var a = items.slice(); var it = a.splice(from, 1)[0]; a.splice(to, 0, it)
        items = a; picked = to
    }
    B.Overlay.modal: Rectangle { color: "#99000000" }
    background: Rectangle { radius: Ui.radiusLarge; color: Skin.c.raised; border.color: Skin.c.lineStrong }
    contentItem: ColumnLayout {
        spacing: Ui.s3
        Heading { text: qsTr("reorder.title") }
        Hint { text: qsTr("reorder.hint"); Layout.fillWidth: true }
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(320, root.items.length * 34 + 4)
            radius: Ui.radiusSmall
            color: Skin.c.field
            border.color: Skin.c.line
            ListView {
                id: list
                anchors.fill: parent
                anchors.margins: 2
                clip: true
                model: root.items
                currentIndex: root.picked
                delegate: Rectangle {
                    id: row
                    required property var modelData
                    required property int index
                    width: ListView.view.width
                    height: 34
                    radius: Ui.radiusSmall - 2
                    color: index === root.picked ? Skin.c.accentSoft : (rowArea.containsMouse ? Skin.c.cardHover : "transparent")
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: Ui.s2
                        anchors.rightMargin: Ui.s2
                        spacing: Ui.s2
                        Icon { name: "grip-vertical"; size: 14; color: Skin.c.textDim }
                        Label { text: root.label(row.modelData); Layout.fillWidth: true; elide: Text.ElideRight; wrapMode: Text.NoWrap }
                        Tag { visible: row.index === 0; text: qsTr("reorder.first"); accent: true }
                    }
                    MouseArea {
                        id: rowArea
                        anchors.fill: parent
                        hoverEnabled: true
                        property int startY: 0
                        onPressed: function(m) { root.picked = row.index; startY = m.y }
                        onPositionChanged: function(m) {
                            if (!pressed) return
                            var to = row.index + Math.round((m.y - startY) / row.height)
                            if (to !== row.index) { root.move(row.index, Math.max(0, Math.min(root.items.length - 1, to))); startY = m.y }
                        }
                    }
                }
            }
        }
        RowLayout {
            spacing: Ui.s2
            Button { small: true; iconName: "arrow-up-to-line"; onClicked: root.move(root.picked, 0) }
            Button { small: true; iconName: "arrow-up"; onClicked: root.move(root.picked, root.picked - 1) }
            Button { small: true; iconName: "arrow-down"; onClicked: root.move(root.picked, root.picked + 1) }
            Item { Layout.fillWidth: true }
            Button { text: qsTr("reorder.reset"); onClicked: { App.orders.forget(root.choice.variable); root.close() } }
            Button { text: qsTr("reorder.cancel"); onClicked: root.close() }
            Button {
                kind: "primary"
                text: qsTr("reorder.save")
                onClicked: {
                    App.orders.save(root.choice.variable, root.items, root.choice.model)
                    var top = root.label(root.items[0])
                    if (root.choice.variable.value !== top && typeof root.items[0] !== "object") root.choice.variable.value = top
                    root.close()
                }
            }
        }
    }
}
