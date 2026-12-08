import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// Counting down to something (gui.kit.popups.Countdown): Cancel, or do it now.
B.Popup {
    id: root
    property var model: null
    parent: B.Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(480, parent.width - 80)
    modal: true
    padding: Ui.s5
    closePolicy: B.Popup.CloseOnEscape
    onClosed: if (model) model.cancel()
    Connections { target: root.model; function onClosing() { root.close(); root.destroy(300) } }
    background: Rectangle { radius: Ui.radiusLarge; color: Skin.c.raised; border.color: Skin.c.lineStrong }
    contentItem: ColumnLayout {
        spacing: Ui.s4
        RowLayout {
            spacing: Ui.s3
            Icon { name: "timer"; size: 24; color: Skin.c.warn }
            Heading { text: root.model ? root.model.title : ""; Layout.fillWidth: true }
        }
        Label { text: root.model ? root.model.text : ""; Layout.fillWidth: true }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            Button { text: root.model ? root.model.nowLabel : ""; onClicked: root.model.finish() }
            Button { kind: "primary"; text: qsTr("btn.cancel"); focus: true; onClicked: root.model.cancel() }
        }
    }
    Component.onCompleted: open()
}
