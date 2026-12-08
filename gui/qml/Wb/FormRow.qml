import QtQuick
import QtQuick.Layouts
import WbCore

// "Label   [control]" - the label column lines up across a Section.
RowLayout {
    id: root
    property string label: ""
    property int labelWidth: 180
    default property alias content: holder.data
    Layout.fillWidth: true
    spacing: Ui.s3
    Label {
        text: root.label
        Layout.preferredWidth: root.labelWidth
        Layout.alignment: Qt.AlignVCenter
        visible: root.label !== ""
    }
    RowLayout {
        id: holder
        spacing: Ui.s2
        Layout.fillWidth: true
    }
}
