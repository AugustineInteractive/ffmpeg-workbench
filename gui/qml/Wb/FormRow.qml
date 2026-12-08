import QtQuick
import QtQuick.Layouts
import WbCore

// "Label   [control]" - the label column lines up across a Section.  In a row too
// narrow for both, the label goes above the control instead.
GridLayout {
    id: root
    property string label: ""
    property int labelWidth: 180
    default property alias content: holder.data
    // what the controls want doesn't change with how the row is laid out: no feedback
    readonly property bool stacked: width > 0 && holder.implicitWidth > width - labelWidth - columnSpacing
    Layout.fillWidth: true
    // a size that doesn't change with the layout below, so stacking can't feed back on itself
    implicitWidth: labelWidth + 160
    columns: stacked ? 1 : 2
    columnSpacing: Ui.s3
    rowSpacing: 4
    Label {
        text: root.label
        Layout.preferredWidth: root.stacked ? -1 : root.labelWidth
        Layout.fillWidth: root.stacked
        Layout.alignment: Qt.AlignVCenter
        visible: root.label !== ""
        dim: root.stacked
    }
    RowLayout {
        id: holder
        spacing: Ui.s2
        Layout.fillWidth: true
        // side by side, the controls' own minimum would make label + controls the
        // row's minimum: it could never get narrow enough to stack and would push
        // the page wider (``stacked`` already goes by what the controls want)
        Layout.minimumWidth: root.stacked ? -1 : 0
    }
}
