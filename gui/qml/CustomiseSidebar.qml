import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// "Customise sidebar…": every section and tool in one list; pick a row, change it
// with the buttons (the same changes as the right-click menus make).
B.Popup {
    id: root
    parent: B.Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(760, parent ? parent.width - 80 : 760)
    height: Math.min(640, parent ? parent.height - 80 : 640)
    modal: true
    focus: true
    padding: Ui.s5
    property string pickedKey: ""
    property string pickedSection: ""
    readonly property bool toolPicked: pickedKey !== ""
    readonly property var edits: Tools.edits
    // the rows: headings and tools, then the hidden ones
    readonly property var rows: {
        var out = []
        var s = Tools.sidebar
        for (var i = 0; i < s.length; ++i) {
            out.push({ heading: true, id: s[i].id, title: s[i].title, icon: s[i].icon })
            for (var j = 0; j < s[i].items.length; ++j)
                out.push({ heading: false, id: s[i].id, key: s[i].items[j].key, title: s[i].items[j].title, icon: s[i].items[j].icon, hidden: false })
        }
        var h = Tools.hiddenCount > 0 ? edits.hidden() : []
        if (h.length) out.push({ heading: true, id: "", title: qsTr("sidebar.hidden_found"), icon: "eye-off" })
        for (var k = 0; k < h.length; ++k) out.push({ heading: false, id: "", key: h[k].key, title: h[k].title, icon: "eye-off", hidden: true })
        return out
    }
    B.Overlay.modal: Rectangle { color: "#99000000" }
    background: Rectangle { radius: Ui.radiusLarge; color: Skin.c.raised; border.color: Skin.c.lineStrong }
    contentItem: ColumnLayout {
        spacing: Ui.s3
        Heading { text: qsTr("sidebar.customise_title") }
        Hint { text: qsTr("sidebar.customise_hint"); Layout.fillWidth: true }
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: Ui.s4
            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                radius: Ui.radiusSmall
                color: Skin.c.sidebar
                border.color: Skin.c.line
                ListView {
                    anchors.fill: parent
                    anchors.margins: 2
                    clip: true
                    model: root.rows
                    B.ScrollBar.vertical: B.ScrollBar {}
                    delegate: Rectangle {
                        required property var modelData
                        readonly property bool picked: modelData.heading ? (!root.toolPicked && root.pickedSection === modelData.id && modelData.id !== "")
                                                                         : root.pickedKey === modelData.key
                        width: ListView.view.width
                        height: modelData.heading ? 30 : 28
                        radius: Ui.radiusSmall - 2
                        color: picked ? Skin.c.accentSoft : "transparent"
                        Row {
                            anchors.verticalCenter: parent.verticalCenter
                            x: modelData.heading ? Ui.s2 : Ui.s5
                            spacing: Ui.s2
                            Icon { name: modelData.icon || ""; size: 14; color: modelData.heading ? Skin.c.sidebarSection : Skin.c.sidebarText; opacity: modelData.hidden ? 0.5 : 1 }
                            Text {
                                text: modelData.heading ? modelData.title.toUpperCase() : modelData.title
                                color: modelData.heading ? Skin.c.sidebarSection : Skin.c.text
                                opacity: modelData.hidden ? 0.6 : 1
                                font.pixelSize: modelData.heading ? 11 : Ui.text
                                font.weight: modelData.heading ? Font.Bold : Font.Normal
                            }
                        }
                        MouseArea {
                            anchors.fill: parent
                            onClicked: {
                                root.pickedSection = parent.modelData.id
                                root.pickedKey = parent.modelData.heading ? "" : parent.modelData.key
                            }
                        }
                    }
                }
            }
            ColumnLayout {
                Layout.alignment: Qt.AlignTop
                Layout.fillWidth: false
                Layout.preferredWidth: 240
                Layout.maximumWidth: 240
                spacing: Ui.s2
                Button { Layout.fillWidth: true; iconName: "pencil"; text: qsTr("sidebar.rename")
                    enabled: root.toolPicked || root.pickedSection !== ""
                    onClicked: root.toolPicked ? root.edits.renameTool(root.pickedKey) : root.edits.renameSection(root.pickedSection) }
                Button { Layout.fillWidth: true; iconName: "arrow-up"; text: qsTr("sidebar.move_up")
                    enabled: root.toolPicked ? root.edits.canMove(root.pickedKey) && root.pickedSection !== "" : (root.pickedSection !== "" && root.pickedSection !== "FAVOURITES")
                    onClicked: root.toolPicked ? root.edits.shiftTool(root.pickedKey, root.pickedSection, -1) : root.edits.shiftSection(root.pickedSection, -1) }
                Button { Layout.fillWidth: true; iconName: "arrow-down"; text: qsTr("sidebar.move_down")
                    enabled: root.toolPicked ? root.edits.canMove(root.pickedKey) && root.pickedSection !== "" : (root.pickedSection !== "" && root.pickedSection !== "FAVOURITES")
                    onClicked: root.toolPicked ? root.edits.shiftTool(root.pickedKey, root.pickedSection, 1) : root.edits.shiftSection(root.pickedSection, 1) }
                Choice {
                    Layout.fillWidth: true
                    enabled: root.toolPicked && root.edits.canMove(root.pickedKey)
                    displayText: qsTr("sidebar.move_to")
                    model: root.toolPicked ? root.edits.sections().map(function(s) { return { value: s.id, text: s.title } }) : []
                    onActivated: function(i) { root.edits.moveTool(root.pickedKey, model[i].value) }
                }
                Button { Layout.fillWidth: true; iconName: "star"; enabled: root.toolPicked
                    text: root.toolPicked && Tools.isFavourite(root.pickedKey) ? qsTr("sidebar.unfavourite") : qsTr("sidebar.favourite")
                    onClicked: root.edits.toggleFavourite(root.pickedKey) }
                Button { Layout.fillWidth: true; iconName: root.pickedSection === "" && root.toolPicked ? "eye" : "eye-off"; enabled: root.toolPicked
                    text: root.pickedSection === "" && root.toolPicked ? qsTr("sidebar.show") : qsTr("sidebar.hide")
                    onClicked: root.pickedSection === "" ? root.edits.show(root.pickedKey) : root.edits.hide(root.pickedKey) }
                MenuSeparator { Layout.fillWidth: true }
                Button { Layout.fillWidth: true; iconName: "folder-plus"; text: qsTr("sidebar.new_section"); onClicked: root.edits.newSection(root.toolPicked ? root.pickedKey : "") }
                Button { Layout.fillWidth: true; iconName: "trash-2"; kind: "danger"; text: qsTr("sidebar.delete_section")
                    enabled: !root.toolPicked && root.pickedSection !== "" && root.edits.ownSection(root.pickedSection)
                    onClicked: root.edits.deleteSection(root.pickedSection) }
                Button { Layout.fillWidth: true; iconName: "rotate-ccw"; text: qsTr("sidebar.reset"); onClicked: root.edits.reset() }
            }
        }
        Button { Layout.alignment: Qt.AlignRight; kind: "primary"; text: qsTr("sidebar.close"); onClicked: root.close() }
    }
}
