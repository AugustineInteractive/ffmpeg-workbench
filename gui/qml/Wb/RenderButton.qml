import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore

// The page's main action.  While its job runs it shows how far along it is and
// a click cancels; afterwards "Show in folder" appears beside it.
//   RenderButton { page: root.page; text: qsTr("replacer.apply") }
RowLayout {
    id: root
    property var page: null
    property var job: page ? page.job : null
    property string text: qsTr("btn.render")
    property string iconName: "play"
    property bool showFolder: true
    readonly property bool busy: job ? job.busy : false
    signal clicked()
    spacing: Ui.s2
    Layout.fillWidth: true

    B.Button {
        id: btn
        Layout.preferredWidth: Math.max(220, label.implicitWidth + 70)
        Layout.preferredHeight: 44
        hoverEnabled: true
        onClicked: {
            if (root.busy) root.job.cancel()
            else { root.clicked(); if (root.page) root.page.render() }
        }
        contentItem: Item {
            Row {
                anchors.centerIn: parent
                spacing: Ui.s2
                Icon {
                    name: root.busy ? "square" : root.iconName
                    size: 18
                    color: Skin.c.textOnAccent
                    anchors.verticalCenter: parent.verticalCenter
                }
                Text {
                    id: label
                    text: !root.busy ? root.text
                        : root.job.state === "queued" ? qsTr("app.status.queued_btn")
                        : root.job.fraction >= 0 ? qsTr("btn.cancel") + "  " + Math.round(root.job.fraction * 100) + "%"
                        : qsTr("btn.cancel")
                    color: Skin.c.textOnAccent
                    font.pixelSize: Ui.textLarge
                    font.weight: Font.DemiBold
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
        }
        background: Rectangle {
            radius: Ui.radius
            clip: true
            color: root.busy ? Skin.c.raised : btn.down ? Skin.c.accentPress
                 : btn.hovered ? Skin.c.accentHover : Skin.c.accent
            border.width: btn.visualFocus ? 2 : 0
            border.color: Skin.c.focus
            Behavior on color { ColorAnimation { duration: Ui.quick } }
            // how far the job is, filling the button
            Rectangle {
                visible: root.busy && root.job.fraction >= 0
                width: parent.width * Math.max(0, root.job ? root.job.fraction : 0)
                height: parent.height
                radius: parent.radius
                color: Skin.c.accent
                opacity: 0.85
                Behavior on width { NumberAnimation { duration: Ui.smooth } }
            }
            Progress {
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                height: 3
                busy: true
                visible: root.busy && root.job.fraction < 0
                color: "transparent"
            }
        }
    }
    Button {
        visible: root.showFolder && root.page && !root.busy
        kind: "ghost"
        iconName: "folder-open"
        text: qsTr("common.open_folder")
        onClicked: root.page.openFolder("")
    }
    Item { Layout.fillWidth: true }
}
