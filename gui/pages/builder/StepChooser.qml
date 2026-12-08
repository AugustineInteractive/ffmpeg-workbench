import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// "Add a step": every tool that can be a step, by sidebar section, with a
// search box.  menu(): [{heading, icon, items: [{kind, name, icon}]}].
B.Popup {
    id: root
    property var menu: []
    signal chosen(string kind)
    parent: B.Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(760, parent.width - 80)
    height: Math.min(600, parent.height - 80)
    modal: true
    padding: Ui.s5
    onOpened: { search.text = ""; search.forceActiveFocus() }
    background: Rectangle { radius: Ui.radiusLarge; color: Skin.c.raised; border.color: Skin.c.lineStrong }
    B.Overlay.modal: Rectangle { color: Skin.c.window; opacity: 0.6 }

    function _match(name) {
        var q = search.text.trim().toLowerCase()
        return q === "" || name.toLowerCase().indexOf(q) >= 0
    }

    contentItem: ColumnLayout {
        spacing: Ui.s3
        RowLayout {
            Layout.fillWidth: true
            Heading { text: qsTr("builder.add_step"); Layout.fillWidth: true }
            Button { kind: "ghost"; small: true; iconName: "x"; onClicked: root.close(); Accessible.name: qsTr("btn.close") }
        }
        Field {
            id: search
            Layout.fillWidth: true
            placeholderText: qsTr("sidebar.search")
            Keys.onReturnPressed: {
                for (var g = 0; g < root.menu.length; ++g)
                    for (var i = 0; i < root.menu[g].items.length; ++i)
                        if (root.menu[g].items[i].ready && root._match(root.menu[g].items[i].name)) { root.chosen(root.menu[g].items[i].kind); root.close(); return }
            }
        }
        B.ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: availableWidth
            clip: true
            ColumnLayout {
                width: parent.width
                spacing: Ui.s3
                Repeater {
                    model: root.menu
                    delegate: ColumnLayout {
                        id: group
                        required property var modelData
                        readonly property int shown: {
                            var n = 0
                            for (var i = 0; i < modelData.items.length; ++i) if (root._match(modelData.items[i].name)) n++
                            return n
                        }
                        visible: shown > 0
                        Layout.fillWidth: true
                        spacing: Ui.s2
                        RowLayout {
                            visible: group.modelData.heading !== ""
                            spacing: Ui.s2
                            Icon { name: group.modelData.icon; size: 14; color: Skin.c.textDim }
                            Text {
                                text: group.modelData.heading
                                color: Skin.c.textDim
                                font.pixelSize: Ui.textSmall
                                font.weight: Font.DemiBold
                                font.capitalization: Font.AllUppercase
                            }
                        }
                        Flow {
                            Layout.fillWidth: true
                            spacing: Ui.s2
                            Repeater {
                                model: group.modelData.items
                                delegate: Button {
                                    required property var modelData
                                    visible: root._match(modelData.name)
                                    enabled: modelData.ready
                                    iconName: modelData.icon
                                    text: modelData.name
                                    kind: modelData.kind === "quick" ? "primary" : "normal"
                                    onClicked: { root.chosen(modelData.kind); root.close() }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
