import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// Something getting ready, with how far it is (gui.kit.popups.Busy).
B.Popup {
    id: root
    property var model: null
    parent: B.Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(420, parent.width - 80)
    modal: true
    padding: Ui.s5
    closePolicy: B.Popup.NoAutoClose
    Connections { target: root.model; function onClosing() { root.close(); root.destroy(300) } }
    background: Rectangle { radius: Ui.radiusLarge; color: Skin.c.raised; border.color: Skin.c.lineStrong }
    contentItem: ColumnLayout {
        spacing: Ui.s3
        Heading { text: root.model ? root.model.title : "" }
        Label { text: root.model ? root.model.text : ""; Layout.fillWidth: true }
        Progress {
            Layout.fillWidth: true
            value: root.model ? Math.max(0, root.model.fraction) : 0
            busy: root.model ? root.model.fraction < 0 : true
        }
        Button {
            visible: root.model ? root.model.cancellable : false
            Layout.alignment: Qt.AlignRight
            text: qsTr("btn.cancel")
            onClicked: root.model.cancel()
        }
    }
    Component.onCompleted: open()
}
