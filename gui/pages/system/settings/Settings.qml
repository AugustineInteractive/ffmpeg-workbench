import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// Settings: its sections listed on the left, the chosen one beside them.
Item {
    id: root
    property var page: null
    readonly property var sections: [
        { key: "appearance", file: "Appearance.qml", icon: "palette", title: qsTr("settings.section_appearance") },
        { key: "language", file: "Language.qml", icon: "languages", title: qsTr("advanced_settings.language") },
        { key: "behaviour", file: "Behaviour.qml", icon: "sliders-horizontal", title: qsTr("settings.tab_behaviour") },
        { key: "defaults", file: "Defaults.qml", icon: "file-cog", title: qsTr("advanced_settings.defaults") },
        { key: "hotkeys", file: "Hotkeys.qml", icon: "keyboard", title: qsTr("settings.tab_hotkeys") },
        { key: "network", file: "Network.qml", icon: "globe", title: qsTr("advanced_settings.network") },
        { key: "privacy", file: "Privacy.qml", icon: "shield-check", title: qsTr("settings.tab_privacy") },
        { key: "storage", file: "Storage.qml", icon: "hard-drive", title: qsTr("settings.tab_storage") },
        { key: "ffmpeg", file: "Ffmpeg.qml", icon: "cpu", title: qsTr("advanced_settings.ffmpeg") },
        { key: "system", file: "SystemInfo.qml", icon: "monitor", title: qsTr("advanced_settings.system_info") },
        { key: "developer", file: "Developer.qml", icon: "square-terminal", title: qsTr("advanced_settings.developer") }
    ]
    readonly property bool compact: width < 780   // a narrow window: the list shows icons only
    readonly property var current: {
        for (var i = 0; i < sections.length; ++i)
            if (page && sections[i].key === page.section) return sections[i]
        return sections[0]
    }

    function load() {
        loader.setSource(Qt.resolvedUrl(current.file), { page: root.page })
        body.contentItem.contentY = 0
    }
    Connections {
        target: root.page
        function onSectionChanged() { root.load() }
    }
    Component.onCompleted: load()

    RowLayout {
        anchors.fill: parent
        spacing: 0

        // the sections
        Rectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: root.compact ? 60 : 236
            color: Skin.c.window
            Rectangle {
                anchors.right: parent.right
                width: 1; height: parent.height
                color: Skin.c.line
            }
            ColumnLayout {
                anchors.fill: parent
                anchors.rightMargin: 1
                spacing: 2
                RowLayout {
                    Layout.margins: root.compact ? Ui.s2 + 1 : Ui.s4
                    Layout.topMargin: Ui.s5
                    Layout.bottomMargin: Ui.s3
                    spacing: Ui.s3
                    Rectangle {
                        width: 38; height: 38; radius: 10
                        color: Skin.c.accentSoft
                        Icon { anchors.centerIn: parent; name: "settings"; size: 20; color: Skin.c.accent }
                    }
                    Text {
                        visible: !root.compact
                        text: qsTr("tab.settings")
                        color: Skin.c.text
                        font.pixelSize: Ui.title
                        font.weight: Font.Bold
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                    }
                }
                Repeater {
                    model: root.sections
                    delegate: Item {
                        id: nav
                        required property var modelData
                        readonly property bool active: root.current.key === modelData.key
                        Layout.fillWidth: true
                        height: 36
                        Rectangle {
                            anchors.fill: parent
                            anchors.leftMargin: Ui.s2
                            anchors.rightMargin: Ui.s2
                            radius: Ui.radiusSmall
                            color: nav.active ? Skin.c.accentSoft : area.containsMouse ? Skin.c.cardHover : "transparent"
                            Behavior on color { ColorAnimation { duration: Ui.quick } }
                            Rectangle {
                                visible: nav.active
                                width: 3; height: parent.height - 14; radius: 2
                                anchors.verticalCenter: parent.verticalCenter
                                anchors.left: parent.left
                                color: Skin.c.accent
                            }
                        }
                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: root.compact ? 20 : Ui.s4 + 2
                            anchors.rightMargin: Ui.s3
                            spacing: Ui.s3
                            Icon { name: nav.modelData.icon; size: root.compact ? 18 : 16; color: nav.active ? Skin.c.accent : Skin.c.textDim }
                            Text {
                                visible: !root.compact
                                text: nav.modelData.title
                                color: nav.active || area.containsMouse ? Skin.c.text : Skin.c.textDim
                                font.pixelSize: Ui.text
                                font.weight: nav.active ? Font.DemiBold : Font.Normal
                                Layout.fillWidth: true
                                elide: Text.ElideRight
                            }
                        }
                        MouseArea {
                            id: area
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.page.section = nav.modelData.key
                        }
                        B.ToolTip.visible: root.compact && area.containsMouse
                        B.ToolTip.text: modelData.title
                        B.ToolTip.delay: 400
                        Accessible.role: Accessible.PageTab
                        Accessible.name: modelData.title
                    }
                }
                Item { Layout.fillHeight: true }
            }
        }

        // the chosen section
        B.ScrollView {
            id: body
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: availableWidth
            clip: true
            B.ScrollBar.horizontal.policy: B.ScrollBar.AlwaysOff
            Item {
                width: body.availableWidth
                implicitHeight: column.implicitHeight + Ui.s6 * 2
                ColumnLayout {
                    id: column
                    width: Math.min(860, body.availableWidth - (root.compact ? Ui.s4 : Ui.s6) * 2)
                    x: (parent.width - width) / 2
                    y: Ui.s5
                    spacing: Ui.s4
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: Ui.s3
                        Icon { name: root.current.icon; size: 22; color: Skin.c.accent }
                        Text {
                            text: root.current.title
                            color: Skin.c.text
                            font.pixelSize: Ui.title
                            font.weight: Font.Bold
                            Layout.fillWidth: true
                            elide: Text.ElideRight
                        }
                    }
                    Loader {
                        id: loader
                        Layout.fillWidth: true
                    }
                }
            }
        }
    }
}
