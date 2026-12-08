import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// The files a page works through (gui.kit.file_list.FileList): click to select
// (Ctrl / Shift for more), drop files or folders on it, and the buttons under it.
//   FileList { list: page.parts.files }
ColumnLayout {
    id: root
    property var list: null
    property int rowsShown: 7
    property string addText: qsTr("converter.btn_add_files")
    property string folderText: qsTr("proxy.add_a_folder")
    property bool showFolder: true
    property string hint: qsTr("converter.or_drop_files_here")
    default property alias extra: more.data
    spacing: Ui.s2
    Layout.fillWidth: true

    Rectangle {
        Layout.fillWidth: true
        implicitHeight: root.rowsShown * 30 + 8
        radius: Ui.radiusSmall
        color: drop.containsDrag ? Skin.c.accentSoft : Skin.c.field
        border.width: drop.containsDrag ? 2 : 1
        border.color: drop.containsDrag ? Skin.c.focus : Skin.c.line

        ListView {
            id: view
            anchors.fill: parent
            anchors.margins: 4
            clip: true
            model: root.list ? root.list.rows : []
            boundsBehavior: Flickable.StopAtBounds
            B.ScrollBar.vertical: B.ScrollBar {}
            delegate: Rectangle {
                id: row
                required property var modelData
                required property int index
                width: ListView.view.width
                height: 30
                radius: Ui.radiusSmall - 2
                color: modelData.selected ? Skin.c.accentSoft : (hover.hovered ? Skin.c.cardHover : "transparent")
                HoverHandler { id: hover }
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: Ui.s2
                    anchors.rightMargin: Ui.s2
                    spacing: Ui.s2
                    Icon { name: "file-video"; size: 14; color: row.modelData.selected ? Skin.c.accent : Skin.c.textDim }
                    Text {
                        Layout.fillWidth: true
                        text: row.modelData.name
                        color: Skin.c.fieldText
                        font.pixelSize: Ui.text
                        font.family: Ui.mono
                        elide: Text.ElideMiddle
                    }
                }
                MouseArea {
                    anchors.fill: parent
                    onClicked: function(e) {
                        root.list.select(row.index, (e.modifiers & Qt.ControlModifier) !== 0,
                                         (e.modifiers & Qt.ShiftModifier) !== 0)
                    }
                }
                B.ToolTip.visible: hover.hovered && row.modelData.path !== row.modelData.name
                B.ToolTip.delay: 800
                B.ToolTip.text: row.modelData.path
            }
        }
        Column {
            anchors.centerIn: parent
            spacing: Ui.s2
            visible: view.count === 0
            Icon { anchors.horizontalCenter: parent.horizontalCenter; name: "files"; size: 28; color: Skin.c.textDim }
            Hint { anchors.horizontalCenter: parent.horizontalCenter; text: qsTr("files.drop_or_browse") }
        }
        DropArea {
            id: drop
            anchors.fill: parent
            onDropped: function(e) {
                if (root.list && e.hasUrls && root.list.drop(e.urls)) e.acceptProposedAction()
            }
        }
    }
    Flow {
        Layout.fillWidth: true
        spacing: Ui.s2
        Button { text: root.addText; iconName: "file-plus"; onClicked: root.list.addFiles() }
        Button { visible: root.showFolder; text: root.folderText; iconName: "folder-plus"; onClicked: root.list.addFolder() }
        Button {
            text: qsTr("converter.btn_remove"); iconName: "trash-2"
            enabled: root.list && root.list.anySelected
            onClicked: root.list.removeSelected()
        }
        Button {
            text: qsTr("converter.btn_clear"); iconName: "eraser"
            enabled: root.list && root.list.count > 0
            onClicked: root.list.clear()
        }
        Hint { text: root.hint; visible: text !== ""; height: Ui.control; verticalAlignment: Text.AlignVCenter }
        Item { id: more; width: childrenRect.width; height: childrenRect.height }
    }
}
