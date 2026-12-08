import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// A row of tabs over a StackLayout: Tabs { id: tabs; model: [qsTr(...), ...] }
// then StackLayout { currentIndex: tabs.current }.
Rectangle {
    id: root
    property var model: []
    property int current: 0
    Layout.fillWidth: true
    implicitHeight: flow.implicitHeight + 8
    radius: Ui.radiusSmall
    color: Skin.c.field
    border.color: Skin.c.line
    Flow {
        id: flow
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        anchors.margins: 4
        spacing: 4
        Repeater {
            model: root.model
            delegate: Button {
                required property var modelData
                required property int index
                small: true
                text: modelData
                kind: root.current === index ? "primary" : "ghost"
                onClicked: root.current = index
            }
        }
    }
}
