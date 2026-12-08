import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// Settings > System info: this computer, for a bug report.
ColumnLayout {
    id: root
    property var page: null
    readonly property var part: page ? page.parts.system : null
    spacing: Ui.s4

    Section {
        iconName: "monitor"
        title: qsTr("adv.sys_hardware")
        RowLayout {
            spacing: Ui.s2
            Button { iconName: "refresh-cw"; text: qsTr("advanced_settings.refresh"); onClicked: root.part.refresh() }
            Button { iconName: "copy"; text: qsTr("settings.copy_all"); onClicked: { info.selectAll(); info.copy(); info.deselect() } }
        }
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: info.implicitHeight + 2
            radius: Ui.radiusSmall
            color: Skin.c.console
            border.color: Skin.c.line
            B.TextArea {
                id: info
                anchors.fill: parent
                anchors.margins: 1
                readOnly: true
                selectByMouse: true
                text: root.part ? root.part.info : ""
                color: Skin.c.consoleText
                font.family: Ui.mono
                font.pixelSize: Ui.textSmall
                wrapMode: TextEdit.Wrap
                selectionColor: Skin.c.accent
                padding: Ui.s3
                background: null
            }
        }
    }
}
