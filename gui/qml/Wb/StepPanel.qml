import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore

// A step's tool, whole, over the page that owns the steps (the All-in-One
// Builder, a custom tab): the tool's own page without its file, output and
// Render, with "Discard changes" and "Save and return" at the bottom.
//   StepPanel { anchors.fill: parent; stage: page.parts.stage }
// (gui/kit/step_mode.py StepStage; each step's page is made once and kept.)
Rectangle {
    id: root
    property var stage: null
    property var _made: ({})        // step uid -> its page's item
    visible: stage ? stage.open : false
    color: Skin.c.window

    function _sync() {
        var uid = stage && stage.open ? stage.uid : ""
        if (uid !== "" && !_made[uid]) {
            var host = stage.host()
            var comp = Qt.createComponent(host.qml)
            if (comp.status !== Component.Ready) {
                console.warn("step " + uid + ": " + comp.errorString())
                return
            }
            var item = comp.createObject(holder, { page: host.view })
            item.anchors.fill = holder
            _made[uid] = item
            stage.adapt(item)
        }
        for (var k in _made) _made[k].visible = (k === uid)
    }
    Connections {
        target: root.stage
        function onChanged() { root._sync() }
        function onDropped(uid) {
            var item = root._made[uid]
            if (item) { item.visible = false; item.destroy(); delete root._made[uid] }
        }
    }
    Component.onCompleted: _sync()

    // nothing under the panel takes the mouse while it's up
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.AllButtons
        hoverEnabled: true
        onWheel: function(w) { w.accepted = true }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: bannerRow.implicitHeight + Ui.s3 * 2
            color: Skin.c.accentSoft
            RowLayout {
                id: bannerRow
                anchors.fill: parent
                anchors.leftMargin: Ui.s5
                anchors.rightMargin: Ui.s5
                spacing: Ui.s3
                Icon { name: "layers"; size: 20; color: Skin.c.accent }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    Heading { text: root.stage ? root.stage.title : ""; Layout.fillWidth: true }
                    Hint {
                        text: root.stage ? root.stage.banner : ""
                        color: Skin.c.text
                        Layout.fillWidth: true
                    }
                }
            }
        }
        Item {
            id: holder
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
        }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Skin.c.line }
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
                Hint {
                    text: root.stage && root.stage.saving ? qsTr("builder.saving") : ""
                    Layout.fillWidth: true
                }
                Button {
                    kind: "ghost"
                    iconName: "undo-2"
                    text: qsTr("builder.discard_return")
                    enabled: root.stage ? !root.stage.saving : false
                    onClicked: root.stage.discard()
                }
                Button {
                    kind: "primary"
                    iconName: "check"
                    text: qsTr("builder.save_return")
                    enabled: root.stage ? !root.stage.saving : false
                    onClicked: root.stage.save()
                }
            }
        }
    }
    Shortcut {
        enabled: root.visible
        sequence: "Escape"
        onActivated: root.stage.discard()
    }
}
