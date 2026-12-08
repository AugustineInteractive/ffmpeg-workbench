import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// One way of connecting: its choice, what it means, and anything it needs below.
ColumnLayout {
    id: root
    property var variable: null
    property var part: null
    property string value: ""
    property alias text: radio.text
    property string detail: ""
    default property alias extra: more.data
    readonly property bool chosen: variable !== null && variable.value === value
    Layout.fillWidth: true
    spacing: 2
    Radio {
        id: radio
        variable: root.variable
        value: root.value
        Layout.fillWidth: true
        font.weight: root.chosen ? Font.DemiBold : Font.Normal
        onClicked: if (root.part) root.part.choose(root.value)
    }
    Hint {
        text: root.detail
        visible: text !== ""
        Layout.fillWidth: true
        Layout.leftMargin: 26
    }
    ColumnLayout {
        id: more
        visible: children.length > 0
        Layout.fillWidth: true
        Layout.leftMargin: 26
        Layout.topMargin: 4
        spacing: Ui.s2
    }
}
