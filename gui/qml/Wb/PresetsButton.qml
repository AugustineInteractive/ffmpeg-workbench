import QtQuick
import QtQuick.Controls.Basic as B
import WbCore

// "★ My presets" in a page's header (gui.kit.my_presets.PresetMenu).
Button {
    id: root
    property var presets: null
    property string flash: ""
    visible: presets !== null
    iconName: "star"
    text: flash !== "" ? flash : qsTr("my_presets.button")
    onClicked: menu.open()
    Timer { id: unflash; interval: 2500; onTriggered: root.flash = "" }
    Connections {
        target: root.presets
        function onFlashed(word) { root.flash = word; unflash.restart() }
    }
    Menu {
        id: menu
        y: root.height + 4
        Instantiator {
            model: root.presets ? root.presets.names : []
            delegate: MenuItem {
                required property var modelData
                text: modelData
                iconName: "star"
                onTriggered: root.presets.use(modelData)
            }
            onObjectAdded: function(i, o) { menu.insertItem(i, o) }
            onObjectRemoved: function(i, o) { menu.removeItem(o) }
        }
        MenuItem {
            text: qsTr("my_presets.none_yet")
            enabled: false
            visible: root.presets && root.presets.names.length === 0
            height: visible ? implicitHeight : 0
        }
        MenuSeparator {}
        MenuItem { text: qsTr("my_presets.save"); iconName: "save"; onTriggered: root.presets.save() }
        MenuItem {
            text: qsTr("my_presets.manage")
            iconName: "list-ordered"
            enabled: root.presets && root.presets.names.length > 0
            onTriggered: manage.open()
        }
        MenuSeparator {}
        MenuItem { text: qsTr("my_presets.save_job"); iconName: "file-down"; onTriggered: root.presets.saveJob() }
        MenuItem { text: qsTr("my_presets.open_job"); iconName: "file-up"; onTriggered: root.presets.openJob() }
    }
    ManagePresets { id: manage; presets: root.presets }
}
