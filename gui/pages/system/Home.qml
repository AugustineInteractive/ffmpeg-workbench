import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// Home: every tool, section by section - the favourites first.  A card opens its
// tool; its star adds it to the favourites (the sidebar's too).
PageView {
    id: root
    maxWidth: 1180
    subtitle: qsTr("home.pick_a_tool_to_get_started_star")
    readonly property real bodyWidth: Math.min(maxWidth, availableWidth - Ui.s6 * 2)
    readonly property int columns: Math.max(2, Math.min(5, Math.floor((bodyWidth + Ui.s3) / 270)))
    readonly property real cell: (bodyWidth - (columns - 1) * Ui.s3) / columns

    // not sure where to begin: Start
    Card {
        Layout.fillWidth: true
        padding: Ui.s4
        color: hot ? Skin.c.accentSoft : Skin.c.card
        onActivated: root.page.goStart()
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s3
            Rectangle {
                width: 40; height: 40; radius: 10
                color: Skin.c.accent
                Icon { anchors.centerIn: parent; name: "compass"; size: 20; color: Skin.c.textOnAccent }
            }
            Label {
                text: qsTr("home.not_sure_which_tool_start_what_do").replace(/\s*›\s*$/, "")
                font.pixelSize: Ui.textLarge
                font.weight: Font.DemiBold
                Layout.fillWidth: true
            }
            Icon { name: "arrow-right"; size: 18; color: Skin.c.accent; mirror: Lang.rtl }
        }
    }

    Repeater {
        model: root.page ? root.page.shown : []
        delegate: ColumnLayout {
            id: group
            required property var modelData
            readonly property bool favourites: modelData.id === "FAVOURITES"
            Layout.fillWidth: true
            Layout.topMargin: Ui.s2
            spacing: Ui.s3
            RowLayout {
                Layout.fillWidth: true
                spacing: Ui.s2
                Icon { name: group.modelData.icon; size: 17; color: group.favourites ? Skin.c.warn : Skin.c.accent }
                Text {
                    text: group.modelData.title
                    color: Skin.c.text
                    font.pixelSize: Ui.textLarge + 1
                    font.weight: Font.Bold
                }
                Text {
                    text: group.modelData.items.length
                    color: Skin.c.textDim
                    font.pixelSize: Ui.textSmall
                    visible: !group.favourites && group.modelData.id !== "QUICK"
                }
                Rectangle { Layout.fillWidth: true; height: 1; color: Skin.c.line; Layout.leftMargin: Ui.s2 }
            }
            GridLayout {
                Layout.fillWidth: true
                columns: root.columns
                columnSpacing: Ui.s3
                rowSpacing: Ui.s3
                Repeater {
                    model: group.modelData.items
                    delegate: HomeTile {
                        required property var modelData
                        Layout.preferredWidth: root.cell
                        Layout.maximumWidth: root.cell
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        tool: modelData
                        onActivated: modelData.new ? newTab.open() : root.page.openTool(modelData.key)
                        onStarred: root.page.toggleFavourite(modelData.key)
                    }
                }
            }
        }
    }

    // a new custom tab: its name first
    B.Popup {
        id: newTab
        parent: B.Overlay.overlay
        anchors.centerIn: parent
        modal: true
        padding: Ui.s5
        width: 420
        onOpened: { name.text = root.page.newTabName; name.selectAll(); name.forceActiveFocus() }
        function ok() { if (root.page.newTab(name.text) !== "") close() }
        background: Rectangle { radius: Ui.radiusLarge; color: Skin.c.card; border.color: Skin.c.lineStrong }
        B.Overlay.modal: Rectangle { color: "#80000000" }
        contentItem: ColumnLayout {
            spacing: Ui.s3
            Heading { text: qsTr("custom.title") }
            Label { text: qsTr("custom.new_ask"); Layout.fillWidth: true }
            B.TextField {
                id: name
                Layout.fillWidth: true
                color: Skin.c.fieldText
                font.pixelSize: Ui.text
                selectByMouse: true
                background: Rectangle { radius: Ui.radiusSmall; color: Skin.c.field; border.width: name.activeFocus ? 2 : 1; border.color: name.activeFocus ? Skin.c.focus : Skin.c.line }
                onAccepted: newTab.ok()
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                spacing: Ui.s2
                Button { kind: "primary"; iconName: "plus"; text: qsTr("btn.ok"); enabled: name.text.trim() !== ""; onClicked: newTab.ok() }
                Button { text: qsTr("btn.cancel"); onClicked: newTab.close() }
            }
        }
    }
}
