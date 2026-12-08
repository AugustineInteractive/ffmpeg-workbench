import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// The tools down the left: search, the pinned tools, then each section (as the
// person arranged it: their names, order, favourites, hidden tools).
Rectangle {
    id: root
    property string current: ""
    property string query: ""
    property var collapsed: ({})
    signal chosen(string key)
    color: Skin.c.sidebar

    SidebarMenus { id: menus; onCustomise: root.customise() }
    function focusSearch() { search.forceActiveFocus(); search.selectAll() }
    function expandAll(open) {
        var c = {}
        if (!open) for (var i = 0; i < Tools.sidebar.length; ++i) c[Tools.sidebar[i].id] = true
        collapsed = c
    }
    signal customiseAsked()
    function customise() { customiseAsked() }
    function matches(item) { return query === "" || item.search.indexOf(query.toLowerCase()) >= 0 }

    Rectangle {  // the line between the sidebar and the page
        anchors.right: parent.right
        width: 1; height: parent.height
        color: Skin.c.line
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.rightMargin: 1
        spacing: 0

        // the app's name
        RowLayout {
            Layout.fillWidth: true
            Layout.margins: Ui.s4
            Layout.bottomMargin: Ui.s3
            spacing: Ui.s2
            Rectangle {
                width: 30; height: 30; radius: 8
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: Skin.c.accent }
                    GradientStop { position: 1; color: Qt.lighter(Skin.c.accent, 1.35) }
                }
                Icon { anchors.centerIn: parent; name: "clapperboard"; size: 17; color: Skin.c.textOnAccent }
            }
            ColumnLayout {
                spacing: 0
                Text { text: "FFmpeg Workbench"; color: Skin.c.text; font.pixelSize: 15; font.weight: Font.Bold }
            }
        }

        // search
        Rectangle {
            Layout.fillWidth: true
            Layout.leftMargin: Ui.s3
            Layout.rightMargin: Ui.s3
            Layout.bottomMargin: Ui.s2
            height: 34
            radius: Ui.radiusSmall
            color: Skin.c.field
            border.width: search.activeFocus ? 2 : 1
            border.color: search.activeFocus ? Skin.c.focus : Skin.c.line
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: Ui.s3
                anchors.rightMargin: Ui.s2
                spacing: Ui.s2
                Icon { name: "search"; size: 15; color: Skin.c.textDim }
                TextInput {
                    id: search
                    Layout.fillWidth: true
                    color: Skin.c.fieldText
                    font.pixelSize: Ui.text
                    clip: true
                    selectByMouse: true
                    onTextChanged: root.query = text
                    Keys.onEscapePressed: text = ""
                    Keys.onReturnPressed: { var first = list.firstMatch(); if (first) root.chosen(first) }
                    Text {
                        anchors.fill: parent
                        verticalAlignment: Text.AlignVCenter
                        text: qsTr("sidebar.search")
                        color: Skin.c.textDim
                        font: search.font
                        visible: search.text === "" && !search.activeFocus
                        elide: Text.ElideRight
                    }
                }
                Text {
                    text: "Ctrl K"
                    color: Skin.c.textDim
                    font.pixelSize: 11
                    visible: search.text === "" && !search.activeFocus
                }
            }
        }

        B.ScrollView {
            id: scroller
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: availableWidth
            clip: true
            B.ScrollBar.horizontal.policy: B.ScrollBar.AlwaysOff

            Column {
                id: list
                width: scroller.availableWidth
                spacing: 2
                topPadding: Ui.s1
                bottomPadding: Ui.s4

                function firstMatch() {
                    for (var i = 0; i < Tools.pinned.length; ++i)
                        if (root.matches(Tools.pinned[i])) return Tools.pinned[i].key
                    for (var s = 0; s < Tools.sidebar.length; ++s)
                        for (var j = 0; j < Tools.sidebar[s].items.length; ++j)
                            if (root.matches(Tools.sidebar[s].items[j])) return Tools.sidebar[s].items[j].key
                    return ""
                }

                Repeater {
                    model: Tools.pinned
                    delegate: SidebarItem {
                        required property var modelData
                        width: list.width
                        entry: modelData
                        visible: root.matches(modelData)
                        active: root.current === modelData.key
                        pinned: true
                        onClicked: root.chosen(modelData.key)
                        onMenuAsked: menus.openTool(modelData.key, "PINNED")
                    }
                }

                Repeater {
                    id: sectionsList
                    model: Tools.sidebar
                    delegate: Column {
                        id: sec
                        required property var modelData
                        width: list.width
                        readonly property bool open: root.query !== "" || !root.collapsed[modelData.id]
                        readonly property int shown: {
                            var n = 0
                            for (var i = 0; i < modelData.items.length; ++i) if (root.matches(modelData.items[i])) n++
                            return n
                        }
                        visible: shown > 0
                        topPadding: Ui.s3

                        // the heading: click to fold the section away
                        Item {
                            width: parent.width
                            height: 28
                            MouseArea {
                                id: headArea
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                acceptedButtons: Qt.LeftButton | Qt.RightButton
                                onClicked: function(m) {
                                    if (m.button === Qt.RightButton) { menus.openSection(sec.modelData.id); return }
                                    var c = Object.assign({}, root.collapsed)
                                    c[sec.modelData.id] = !c[sec.modelData.id]
                                    root.collapsed = c
                                }
                            }
                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: Ui.s4
                                anchors.rightMargin: Ui.s3
                                spacing: Ui.s2
                                Icon { name: sec.modelData.icon; size: 13; color: headArea.containsMouse ? Skin.c.text : Skin.c.sidebarSection }
                                Text {
                                    text: sec.modelData.title.toUpperCase()
                                    color: headArea.containsMouse ? Skin.c.text : Skin.c.sidebarSection
                                    font.pixelSize: 11
                                    font.weight: Font.Bold
                                    font.letterSpacing: 0.8
                                    Layout.fillWidth: true
                                    elide: Text.ElideRight
                                }
                                Icon {
                                    name: "chevron-down"
                                    size: 13
                                    color: Skin.c.sidebarSection
                                    rotation: sec.open ? 0 : -90
                                    Behavior on rotation { NumberAnimation { duration: Ui.quick } }
                                }
                            }
                        }
                        Repeater {
                            model: sec.open ? sec.modelData.items : []
                            delegate: SidebarItem {
                                required property var modelData
                                width: list.width
                                entry: modelData
                                visible: root.matches(modelData)
                                active: root.current === modelData.key
                                onClicked: root.chosen(modelData.key)
                                onMenuAsked: menus.openTool(modelData.key, sec.modelData.id)
                            }
                        }
                    }
                }
                // "Hidden tabs (n)": show them again
                Item {
                    width: list.width
                    height: 34
                    visible: Tools.hiddenCount > 0 && root.query === ""
                    MouseArea {
                        id: hiddenArea
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: menus.openHidden()
                    }
                    Row {
                        anchors.verticalCenter: parent.verticalCenter
                        x: Ui.s4 + 2
                        spacing: Ui.s3
                        Icon { name: "eye-off"; size: 14; color: hiddenArea.containsMouse ? Skin.c.text : Skin.c.sidebarSection }
                        Text {
                            text: Lang.t("sidebar.hidden_count").replace("{count}", Tools.hiddenCount)
                            color: hiddenArea.containsMouse ? Skin.c.text : Skin.c.sidebarSection
                            font.pixelSize: Ui.textSmall
                        }
                    }
                }
            }
        }
    }
}
