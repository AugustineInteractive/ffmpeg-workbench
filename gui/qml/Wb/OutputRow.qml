import QtQuick
import QtQuick.Layouts
import WbCore

// Where the result goes (a gui.kit.page.SaveBox), with "Show in folder".
FileRow {
    id: root
    save: true
    label: qsTr("common.output_file")
    placeholder: qsTr("files.output_placeholder")
    browseText: qsTr("btn.choose")
    iconName: "file-output"
}
