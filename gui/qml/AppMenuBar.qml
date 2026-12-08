import QtQuick
import QtQuick.Controls.Basic as B
import WbCore
import Wb

// The menu bar: File, Edit, one menu per section of tools, View, Help.
B.MenuBar {
    id: root
    property var window: null
    property var sidebar: null
    font.pixelSize: Ui.text
    delegate: B.MenuBarItem {
        id: item
        implicitHeight: 30
        contentItem: Text {
            text: item.text
            color: item.highlighted ? Skin.c.text : Skin.c.textDim
            font.pixelSize: Ui.text
            verticalAlignment: Text.AlignVCenter
        }
        background: Rectangle {
            radius: Ui.radiusSmall
            color: item.highlighted ? Skin.c.raised : "transparent"
        }
    }
    background: Rectangle {
        color: Skin.c.sidebar
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Skin.c.line }
    }

    Menu {
        title: qsTr("menu.file")
        MenuItem { text: qsTr("menu.start_what_do_you_want_to_do"); iconName: "rocket"; shortcutText: App.keyLabel("global.start_page"); onTriggered: root.window.open("start") }
        MenuItem { text: qsTr("menu.home_all_tools"); iconName: "house"; shortcutText: App.keyLabel("global.home_page"); onTriggered: root.window.open("home") }
        MenuSeparator {}
        MenuItem { text: qsTr("menu.open_video_file"); iconName: "folder-open"; shortcutText: App.keyLabel("global.open_file"); onTriggered: App.askOpen() }
        Menu {
            id: recent
            title: qsTr("menu.recent_files")
            Instantiator {
                model: App.recentFiles
                delegate: MenuItem {
                    required property var modelData
                    text: modelData.split(/[\\/]/).pop()
                    iconName: "file-video"
                    onTriggered: App.openRecent(modelData)
                }
                onObjectAdded: function(i, o) { recent.insertItem(i, o) }
                onObjectRemoved: function(i, o) { recent.removeItem(o) }
            }
            MenuSeparator { visible: App.recentFiles.length > 0 }
            MenuItem {
                text: App.recentFiles.length > 0 ? qsTr("files.clear_recent_files") : qsTr("files.no_recent_files")
                enabled: App.recentFiles.length > 0
                onTriggered: App.clearRecent()
            }
        }
        MenuSeparator {}
        MenuItem { text: qsTr("menu.open_output_folder"); iconName: "folder-output"; shortcutText: App.keyLabel("global.output_folder"); onTriggered: App.openOutputFolder() }
        MenuSeparator {}
        MenuItem { text: qsTr("menu.exit"); iconName: "log-out"; shortcutText: App.keyLabel("global.quit"); onTriggered: root.window.close() }
    }
    Menu {
        title: qsTr("menu.edit")
        MenuItem { text: qsTr("tab.settings"); iconName: "settings"; shortcutText: App.keyLabel("global.settings"); onTriggered: root.window.open("settings") }
        MenuItem { text: qsTr("hotkeys.title"); iconName: "keyboard"; shortcutText: App.keyLabel("global.hotkeys"); onTriggered: App.show_hotkeys() }
    }
    // a menu per section of tools (filled when it opens, so new tabs are there)
    Instantiator {
        id: toolMenus
        model: Tools.menus()
        delegate: Menu {
            id: menu
            required property var modelData
            title: modelData.title
            Instantiator {
                model: menu.modelData.items
                delegate: MenuItem {
                    required property var modelData
                    text: modelData.title
                    iconName: modelData.icon
                    shortcutText: modelData.shortcut
                    onTriggered: root.window.open(modelData.key)
                }
                onObjectAdded: function(i, o) { menu.insertItem(i, o) }
                onObjectRemoved: function(i, o) { menu.removeItem(o) }
            }
        }
        onObjectAdded: function(i, o) { root.insertMenu(2 + i, o) }
        onObjectRemoved: function(i, o) { root.removeMenu(o) }
    }
    Connections { target: Tools; function onChanged() { toolMenus.model = Tools.menus() } }
    Menu {
        title: qsTr("menu.view")
        Menu {
            id: themes
            title: qsTr("menu.theme")
            Instantiator {
                model: Skin.names()
                delegate: MenuItem {
                    required property var modelData
                    text: modelData
                    checkable: true
                    checked: Skin.name === modelData
                    onTriggered: Skin.use(modelData)
                }
                onObjectAdded: function(i, o) { themes.insertItem(i, o) }
                onObjectRemoved: function(i, o) { themes.removeItem(o) }
            }
        }
        MenuSeparator {}
        MenuItem { text: qsTr("menu.expand_all_categories"); iconName: "chevrons-down"; onTriggered: root.sidebar.expandAll(true) }
        MenuItem { text: qsTr("menu.collapse_all_categories"); iconName: "chevrons-up"; onTriggered: root.sidebar.expandAll(false) }
        MenuItem { text: qsTr("sidebar.customise"); iconName: "list-tree"; onTriggered: root.sidebar.customise() }
        MenuSeparator {}
        MenuItem { text: qsTr("menu.full_screen"); iconName: "maximize"; shortcutText: App.keyLabel("global.full_screen"); onTriggered: App.fullScreenRequested() }
    }
    Menu {
        title: qsTr("menu.help")
        MenuItem { text: qsTr("shell_app.keyboard_shortcuts"); iconName: "keyboard"; shortcutText: App.keyLabel("global.help"); onTriggered: App.showShortcuts() }
        MenuItem { text: qsTr("adv.tab.system"); iconName: "monitor"; onTriggered: App.showSystemInfo() }
        MenuItem { text: qsTr("menu.check_for_tool_updates"); iconName: "refresh-cw"; onTriggered: App.versions.checkAll() }
        MenuItem { text: qsTr("crash.open_log_folder"); iconName: "scroll-text"; onTriggered: App.openLogs() }
        MenuSeparator {}
        MenuItem { text: Lang.t("shell_app.about_app_name").replace("{app_name}", "FFmpeg Workbench"); iconName: "info"; onTriggered: App.about() }
    }
}
