import QtQuick
import QtQuick.Controls.Basic as B
import WbCore
import Wb

// The sidebar's right-click menus (gui/sidebar_edits.py does what they say):
// on a tool, on a section's heading, and on "Hidden tabs".
Item {
    id: root
    signal customise()
    property string key: ""
    property string sectionId: ""
    readonly property var edits: Tools.edits

    function openTool(k, sid) { key = k; sectionId = sid; moveTo.fill(); toolMenu.popup() }
    function openSection(sid) { sectionId = sid; sectionMenu.popup() }
    function openHidden() { hiddenMenu.fill(); hiddenMenu.popup() }

    Menu {
        id: toolMenu
        MenuItem { text: qsTr("sidebar.rename"); iconName: "pencil"; onTriggered: root.edits.renameTool(root.key) }
        Menu {
            id: moveTo
            title: qsTr("sidebar.move_to")
            enabled: root.edits ? root.edits.canMove(root.key) : false
            property var made: []
            function fill() {
                for (var i = 0; i < made.length; ++i) { removeItem(made[i]); made[i].destroy() }
                made = []
                var here = root.edits.sectionOf(root.key)
                var list = root.edits.sections()
                for (var j = 0; j < list.length; ++j) {
                    var it = entry.createObject(null, { text: list[j].title, sectionId: list[j].id, checkable: true, checked: list[j].id === here })
                    insertItem(j, it); made.push(it)
                }
            }
            Component {
                id: entry
                MenuItem {
                    property string sectionId: ""
                    onTriggered: root.edits.moveTool(root.key, sectionId)
                }
            }
            MenuSeparator {}
            MenuItem { text: qsTr("sidebar.new_section"); iconName: "folder-plus"; onTriggered: root.edits.newSection(root.key) }
        }
        MenuItem { text: qsTr("sidebar.move_up"); iconName: "arrow-up"; enabled: root.edits ? root.edits.canMove(root.key) : false; onTriggered: root.edits.shiftTool(root.key, root.sectionId, -1) }
        MenuItem { text: qsTr("sidebar.move_down"); iconName: "arrow-down"; enabled: root.edits ? root.edits.canMove(root.key) : false; onTriggered: root.edits.shiftTool(root.key, root.sectionId, 1) }
        MenuItem {
            text: Tools.isFavourite(root.key) ? qsTr("sidebar.unfavourite") : qsTr("sidebar.favourite")
            iconName: Tools.isFavourite(root.key) ? "star-off" : "star"
            onTriggered: root.edits.toggleFavourite(root.key)
        }
        MenuItem { text: qsTr("sidebar.hide"); iconName: "eye-off"; onTriggered: root.edits.hide(root.key) }
        MenuSeparator {}
        MenuItem { text: qsTr("sidebar.customise"); iconName: "list-tree"; onTriggered: root.customise() }
    }
    Menu {
        id: sectionMenu
        MenuItem { text: qsTr("sidebar.rename"); iconName: "pencil"; onTriggered: root.edits.renameSection(root.sectionId) }
        MenuItem { text: qsTr("sidebar.move_up"); iconName: "arrow-up"; enabled: root.sectionId !== "FAVOURITES"; onTriggered: root.edits.shiftSection(root.sectionId, -1) }
        MenuItem { text: qsTr("sidebar.move_down"); iconName: "arrow-down"; enabled: root.sectionId !== "FAVOURITES"; onTriggered: root.edits.shiftSection(root.sectionId, 1) }
        MenuItem { text: qsTr("sidebar.new_section"); iconName: "folder-plus"; onTriggered: root.edits.newSection("") }
        MenuItem { text: qsTr("sidebar.delete_section"); iconName: "trash-2"; enabled: root.edits ? root.edits.ownSection(root.sectionId) : false; onTriggered: root.edits.deleteSection(root.sectionId) }
        MenuSeparator {}
        MenuItem { text: qsTr("sidebar.customise"); iconName: "list-tree"; onTriggered: root.customise() }
        MenuItem { text: qsTr("sidebar.reset"); iconName: "rotate-ccw"; onTriggered: root.edits.reset() }
    }
    Menu {
        id: hiddenMenu
        property var made: []
        function fill() {
            for (var i = 0; i < made.length; ++i) { removeItem(made[i]); made[i].destroy() }
            made = []
            var list = root.edits.hidden()
            for (var j = 0; j < list.length; ++j) {
                var it = showOne.createObject(null, { text: Lang.t("sidebar.show_again").replace("{name}", list[j].title), toolKey: list[j].key })
                insertItem(j, it); made.push(it)
            }
        }
        Component {
            id: showOne
            MenuItem {
                property string toolKey: ""
                iconName: "eye"
                onTriggered: root.edits.show(toolKey)
            }
        }
        MenuSeparator {}
        MenuItem { text: qsTr("sidebar.show_all"); iconName: "eye"; onTriggered: root.edits.showAll() }
        MenuItem { text: qsTr("sidebar.customise"); iconName: "list-tree"; onTriggered: root.customise() }
    }
}
