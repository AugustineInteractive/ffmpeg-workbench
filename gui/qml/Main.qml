import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// The window: the sidebar of tools on the left, the open tool's page beside it,
// the status bar along the bottom.
B.ApplicationWindow {
    id: win
    required property bool startVisible
    width: 1320
    height: 860
    minimumWidth: 900
    minimumHeight: 600
    visible: startVisible
    title: (App.current ? Tools.title(App.current) + "  —  " : "") + "FFmpeg Workbench"
    color: Skin.c.window
    LayoutMirroring.enabled: Lang.rtl
    LayoutMirroring.childrenInherit: true
    font.pixelSize: Ui.text

    menuBar: AppMenuBar { window: win; sidebar: sidebar }

    onClosing: function(close) { close.accepted = App.mayClose() }

    property var _made: ({})       // key -> the page's item, once made
    property string current: ""

    function open(key) {
        if (!key || key === current) return
        var item = _made[key]
        if (!item) {
            var page = App.page(key)
            var comp = Qt.createComponent(App.pageQml(key))
            if (comp.status !== Component.Ready) {
                console.warn("page " + key + ": " + comp.errorString())
                comp = Qt.createComponent("../pages/Missing.qml")
            }
            item = comp.createObject(host, { page: page })
            item.anchors.fill = host
            _made[key] = item
        }
        for (var k in _made) _made[k].visible = (k === key)
        current = key
        App.shown(key)
    }
    function pageItem(key) { return _made[key] || null }
    function openCustomise() { customiseSidebar.open() }
    function forget(key) {
        var item = _made[key]
        if (!item) return
        delete _made[key]
        item.destroy()
        if (current === key) current = ""
    }

    Connections {
        target: Popups
        function onRequested(kind, model) {
            var comp = Qt.createComponent("popups/" + kind + ".qml")
            if (comp.status === Component.Ready) comp.createObject(win.contentItem, { model: model })
            else console.warn("popup " + kind + ": " + comp.errorString())
        }
    }
    Connections {
        target: App
        function onShowRequested(key) { win.open(key) }
        function onSearchRequested() { sidebar.focusSearch() }
        function onFullScreenRequested() { win.visibility = win.visibility === Window.FullScreen ? Window.Windowed : Window.FullScreen }
        function onQuitRequested() { win.close() }
        function onNotice(tone, text, path) { notice.show(tone, text, path) }
        function onPageClosed(key) {
            var item = win._made[key]
            if (item) { item.visible = false; item.destroy(); delete win._made[key] }
            if (win.current === key) win.current = ""
        }
    }

    Shortcut { sequence: "Ctrl+K"; onActivated: sidebar.focusSearch() }

    // every key nothing on the page used comes here: a shortcut, maybe
    Item {
        anchors.fill: parent
        focus: true
        Keys.onPressed: function(e) { if (App.keyPressed(e.key, e.modifiers)) e.accepted = true }
    RowLayout {
        anchors.fill: parent
        spacing: 0
        Sidebar {
            id: sidebar
            Layout.fillHeight: true
            Layout.preferredWidth: 260
            current: win.current
            onChosen: function(key) { win.open(key) }
            onCustomiseAsked: customiseSidebar.open()
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0
            Item {
                id: host
                Layout.fillWidth: true
                Layout.fillHeight: true
                DropArea {
                    anchors.fill: parent
                    onDropped: function(e) { if (e.hasUrls && App.dropFiles(e.urls)) e.acceptProposedAction() }
                }
                Welcome { anchors.fill: parent; visible: win.current === "" }
            }
            StatusBar { Layout.fillWidth: true }
        }
    }
    }

    Stars { anchors.fill: parent; z: 50 }
    Notice { id: notice }
    CustomiseSidebar { id: customiseSidebar }
    MessageBox { id: messageBox }
    Component.onCompleted: open(App.firstPage())
}
