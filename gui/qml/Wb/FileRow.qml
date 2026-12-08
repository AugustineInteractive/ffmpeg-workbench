import QtQuick
import QtQuick.Layouts
import WbCore

// A file box (gui.kit.page.FileBox): label, path, Browse, and a line about the
// file once one is chosen.  Files can be dropped on it.
//   FileRow { box: page.parts.src_row; label: qsTr("replacer.video") }
Item {
    id: root
    property var box: null
    property string label: ""
    property string placeholder: qsTr("files.drop_or_browse")
    property string browseText: qsTr("btn.browse")
    property string iconName: box && box.qmlKind === "folder" ? "folder" : "file"
    property bool save: false          // a SaveBox: Choose… instead of Browse
    property int labelWidth: 150
    implicitWidth: 520
    implicitHeight: col.implicitHeight
    Layout.fillWidth: true

    ColumnLayout {
        id: col
        anchors.left: parent.left
        anchors.right: parent.right
        spacing: 4
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Label {
                text: root.label
                visible: root.label !== ""
                Layout.preferredWidth: root.labelWidth
                font.weight: Font.DemiBold
                wrapMode: Text.Wrap
            }
            Rectangle {
                id: well
                Layout.fillWidth: true
                implicitHeight: Ui.control
                radius: Ui.radiusSmall
                color: drop.containsDrag ? Skin.c.accentSoft : Skin.c.field
                border.width: drop.containsDrag || field.activeFocus ? 2 : 1
                border.color: drop.containsDrag || field.activeFocus ? Skin.c.focus : Skin.c.line
                Behavior on color { ColorAnimation { duration: Ui.quick } }
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: Ui.s3
                    anchors.rightMargin: 4
                    spacing: Ui.s2
                    Icon { name: root.iconName; size: 16; color: Skin.c.textDim }
                    TextInput {
                        id: field
                        Layout.fillWidth: true
                        text: root.box ? root.box.text : ""
                        onTextEdited: if (root.box) root.box.text = text
                        color: Skin.c.fieldText
                        selectionColor: Skin.c.accent
                        selectedTextColor: Skin.c.textOnAccent
                        font.pixelSize: Ui.text
                        clip: true
                        selectByMouse: true
                        verticalAlignment: TextInput.AlignVCenter
                        Text {
                            objectName: "placeholder"
                            anchors.fill: parent
                            text: root.placeholder
                            color: Skin.c.textDim
                            font: field.font
                            verticalAlignment: Text.AlignVCenter
                            visible: field.text === "" && !field.activeFocus
                            elide: Text.ElideRight
                        }
                    }
                    Button {
                        kind: "ghost"
                        small: true
                        iconName: "x"
                        visible: field.text !== ""
                        onClicked: root.box.clear()
                        Accessible.name: qsTr("btn.clear")
                    }
                }
                DropArea {
                    id: drop
                    anchors.fill: parent
                    onDropped: function(e) {
                        if (root.box && e.hasUrls && root.box.drop(e.urls)) e.acceptProposedAction()
                    }
                }
            }
            Button {
                text: root.browseText
                iconName: root.save ? "save" : "folder-open"
                onClicked: root.box.browse()
            }
        }
        Hint {
            text: root.box ? root.box.info : ""
            visible: text !== ""
            Layout.leftMargin: root.label !== "" ? root.labelWidth + Ui.s2 : 0
            Layout.fillWidth: true
        }
    }
}
