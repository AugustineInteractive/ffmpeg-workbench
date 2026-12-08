import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Designing a custom tab: the kinds of block on the left (drag one into the tab,
// or click it to add it at the end), the tab's blocks in the middle (drag one to
// move it, click it to set it up), and the chosen block's settings - or the tab's
// own - on the right.  gui/pages/custom/editor.py does the changes.
Rectangle {
    id: root
    property var page: null
    readonly property var editor: page ? page.parts.editor : null
    readonly property string chosen: editor ? editor.selected : ""
    property int dropIndex: -1          // where a dragged block would land
    color: Skin.c.window

    function blockAt(uid) {
        var list = page ? page.blocks : []
        for (var i = 0; i < list.length; ++i) if (list[i] && list[i].uid === uid) return list[i]
        return null
    }
    // where in the list a drop at canvas y lands (0..count)
    function indexAt(y) {
        var cards = column.children
        var n = 0
        for (var i = 0; i < cards.length; ++i) {
            var c = cards[i]
            if (!c.isCard) continue
            if (y < c.y + c.height / 2) return n
            n++
        }
        return n
    }
    // a block (or a kind from the palette) dragged to *item*'s place
    function hover(item) {
        var p = item.mapToItem(canvasScroll, item.width / 2, item.height / 2)
        var inside = p.x >= 0 && p.y >= 0 && p.x <= canvasScroll.width && p.y <= canvasScroll.height
        dropIndex = inside ? indexAt(item.mapToItem(column, 0, item.height / 2).y) : -1
    }
    function release(item, kind, uid) {
        hover(item)
        var at = dropIndex
        dropIndex = -1
        if (at < 0) return
        if (uid !== "") editor.move(uid, at)
        else editor.add(kind, at)
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        // the bar along the top
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: bar.implicitHeight + Ui.s3 * 2
            color: Skin.c.card
            RowLayout {
                id: bar
                anchors.fill: parent
                anchors.leftMargin: Ui.s5
                anchors.rightMargin: Ui.s5
                spacing: Ui.s3
                Icon { name: "pencil"; size: 20; color: Skin.c.accent }
                ColumnLayout {
                    spacing: 0
                    Layout.fillWidth: true
                    Heading { text: root.page ? root.page.tabName : ""; Layout.fillWidth: true; elide: Text.ElideRight }
                    Hint { text: qsTr("custom.editor_hint"); Layout.fillWidth: true }
                }
                Button {
                    kind: "primary"
                    iconName: "check"
                    text: qsTr("custom.done_editing")
                    onClicked: root.page.toggleEdit()
                }
            }
        }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Skin.c.line }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            // ── the palette ──
            Rectangle {
                Layout.fillHeight: true
                Layout.preferredWidth: Math.min(230, root.width * 0.24)
                color: Skin.c.card
                B.ScrollView {
                    anchors.fill: parent
                    contentWidth: availableWidth
                    ColumnLayout {
                        width: parent.width
                        spacing: Ui.s2
                        Item { height: Ui.s2 }
                        Repeater {
                            model: root.editor ? root.editor.palette : []
                            delegate: ColumnLayout {
                                id: group
                                required property var modelData
                                Layout.fillWidth: true
                                Layout.leftMargin: Ui.s3
                                Layout.rightMargin: Ui.s3
                                spacing: Ui.s1
                                Text {
                                    text: group.modelData.heading
                                    color: Skin.c.textDim
                                    font.pixelSize: Ui.textSmall
                                    font.weight: Font.DemiBold
                                    font.capitalization: Font.AllUppercase
                                    Layout.topMargin: Ui.s2
                                    Layout.fillWidth: true
                                    elide: Text.ElideRight
                                }
                                Repeater {
                                    model: group.modelData.items
                                    delegate: PaletteChip {
                                        required property var modelData
                                        Layout.fillWidth: true
                                        kind: modelData.kind
                                        title: modelData.title
                                        iconName: modelData.icon
                                        dragParent: root
                                        onAdded: root.editor.add(kind, -1)
                                    }
                                }
                            }
                        }
                        Item { height: Ui.s4 }
                    }
                }
            }
            Rectangle { Layout.fillHeight: true; implicitWidth: 1; color: Skin.c.line }

            // ── the tab's blocks ──
            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true
                B.ScrollView {
                    id: canvasScroll
                    anchors.fill: parent
                    contentWidth: availableWidth
                    Item {
                        width: canvasScroll.availableWidth
                        implicitHeight: column.implicitHeight + Ui.s5 * 2
                        Column {
                            id: column
                            x: Ui.s5
                            y: Ui.s5
                            width: parent.width - Ui.s5 * 2
                            spacing: Ui.s2
                            Repeater {
                                model: root.page ? root.page.blocks : []
                                delegate: BlockCard {
                                    required property var modelData
                                    required property int index
                                    width: column.width
                                    block: modelData
                                    editor: root.editor
                                    dragParent: root
                                    chosen: root.chosen === modelData.uid
                                    lineAbove: root.dropIndex === index
                                }
                            }
                            // the end of the list: a drop here goes last
                            Rectangle {
                                width: column.width
                                height: 56
                                radius: Ui.radius
                                color: "transparent"
                                border.color: root.dropIndex >= 0 && root.dropIndex === (root.page ? root.page.blocks.length : 0)
                                              ? Skin.c.accent : Skin.c.line
                                border.width: 1
                                Hint {
                                    anchors.centerIn: parent
                                    text: qsTr("custom.drop_here")
                                }
                            }
                        }
                        TapHandler { onTapped: root.editor.select("") }
                    }
                }
            }
            Rectangle { Layout.fillHeight: true; implicitWidth: 1; color: Skin.c.line }

            // ── the settings ──
            Rectangle {
                Layout.fillHeight: true
                Layout.preferredWidth: Math.min(340, root.width * 0.33)
                color: Skin.c.card
                Inspector {
                    anchors.fill: parent
                    page: root.page
                    block: root.blockAt(root.chosen)
                }
            }
        }
    }
}
