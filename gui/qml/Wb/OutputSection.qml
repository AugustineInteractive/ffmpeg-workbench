import QtQuick
import QtQuick.Layouts
import WbCore

// The page's "Output" card: how the video is encoded (when the page has an
// encoder) and where the result is saved.  More can go inside, under them.
//   OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
Section {
    id: root
    property var encoder: null
    property var box: null
    property string label: qsTr("common.output_file")
    default property alias extra: more.data
    iconName: "file-output"
    title: qsTr("section.output")
    Loader {
        Layout.fillWidth: true
        active: root.encoder !== null
        visible: active
        sourceComponent: EncoderBox { encoder: root.encoder }
    }
    OutputRow { box: root.box; label: root.label }
    ColumnLayout { id: more; Layout.fillWidth: true; spacing: Ui.s3 }
}
