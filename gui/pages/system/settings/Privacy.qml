import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Settings > Privacy: the log, custom tabs' own Python code, and deleting securely.
ColumnLayout {
    id: root
    property var page: null
    readonly property var part: page ? page.parts.privacy : null
    spacing: Ui.s4

    Section {
        iconName: "shield-check"
        title: qsTr("settings.privacy_what")
        Check { text: qsTr("privacy.keep_logs"); variable: root.part.vars.keep_var; Layout.fillWidth: true }
        Hint { text: qsTr("privacy.keep_logs_hint"); Layout.fillWidth: true; Layout.leftMargin: 26 }
        Check { text: qsTr("privacy.allow_python"); variable: root.part.vars.python_var; Layout.fillWidth: true; Layout.topMargin: Ui.s2 }
        Hint { text: qsTr("privacy.allow_python_hint"); Layout.fillWidth: true; Layout.leftMargin: 26 }
        StatusLine { part: root.part }
    }

    Section {
        iconName: "trash-2"
        title: qsTr("privacy.shred_title")
        hint: qsTr("privacy.shred_hint")
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: target.implicitHeight + Ui.s3 * 2
            radius: Ui.radiusSmall
            color: Skin.c.field
            border.color: Skin.c.line
            RowLayout {
                anchors.fill: parent
                anchors.margins: Ui.s3
                spacing: Ui.s2
                Icon { name: "file-text"; size: 16; color: Skin.c.textDim; Layout.alignment: Qt.AlignTop }
                Label { id: target; text: root.part.target; Layout.fillWidth: true; wrapMode: Text.WrapAnywhere }
            }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { iconName: "files"; text: qsTr("privacy.choose_files"); onClicked: root.part.chooseFiles() }
            Button { iconName: "folder-open"; text: qsTr("privacy.choose_folder"); onClicked: root.part.chooseFolder() }
            Button { kind: "ghost"; iconName: "file-text"; text: qsTr("privacy.back_to_logs"); onClicked: root.part.useLogs() }
        }
        Button {
            kind: "danger"
            iconName: "trash-2"
            text: qsTr("privacy.shred_now")
            enabled: !root.part.busy
            onClicked: root.part.shredNow()
        }
    }
}
