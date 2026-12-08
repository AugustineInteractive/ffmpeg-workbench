import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// On Tails or Whonix: what the system does with the network; on Tails, letting
// downloads go direct for this session (not anonymous), with the admin password.
Section {
    id: root
    property var part: null
    visible: part !== null && part.special !== ""
    iconName: "shield"
    title: part && part.special === "whonix" ? "Whonix" : "Tails"
    Label {
        text: root.part && root.part.special === "whonix"
              ? qsTr("advanced_settings.whonix_s_gateway_already_sends_all_traffic")
              : qsTr("advanced_settings.tails_sends_everything_through_tor_and_some")
        Layout.fillWidth: true
    }
    ColumnLayout {
        visible: root.part !== null && root.part.special === "tails"
        Layout.fillWidth: true
        spacing: Ui.s2
        Hint {
            text: root.part ? root.part.state : ""
            color: root.part && root.part.on ? Skin.c.bad : Skin.c.textDim
            Layout.fillWidth: true
        }
        RowLayout {
            spacing: Ui.s2
            Button {
                kind: "danger"
                text: qsTr("advanced_settings.allow_direct_downloads_not_anonymous")
                onClicked: if (root.part.askToEnable()) password.open()
            }
            Button { text: qsTr("advanced_settings.turn_off"); onClicked: root.part.disable() }
        }
    }

    B.Popup {
        id: password
        parent: B.Overlay.overlay
        anchors.centerIn: parent
        modal: true
        padding: Ui.s5
        width: 400
        onOpened: { pw.text = ""; error.text = ""; pw.forceActiveFocus() }
        onClosed: pw.text = ""
        function ok() {
            var why = root.part.enable(pw.text, remember.checked)
            pw.text = ""
            if (why === "") close()
            else error.text = why
        }
        background: Rectangle { radius: Ui.radiusLarge; color: Skin.c.card; border.color: Skin.c.lineStrong }
        B.Overlay.modal: Rectangle { color: "#80000000" }
        contentItem: ColumnLayout {
            spacing: Ui.s3
            Label { text: qsTr("advanced_settings.tails_administration_password_set_at_the_welcome"); Layout.fillWidth: true }
            B.TextField {
                id: pw
                Layout.fillWidth: true
                echoMode: TextInput.Password
                color: Skin.c.fieldText
                background: Rectangle { radius: Ui.radiusSmall; color: Skin.c.field; border.color: pw.activeFocus ? Skin.c.focus : Skin.c.line }
                onAccepted: password.ok()
            }
            B.CheckBox {
                id: remember
                text: qsTr("advanced_settings.remember_it_until_i_close_the_app")
                contentItem: Label { text: remember.text; leftPadding: remember.indicator.width + 6 }
            }
            Label { id: error; color: Skin.c.bad; visible: text !== ""; Layout.fillWidth: true }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                spacing: Ui.s2
                Button { kind: "primary"; text: qsTr("advanced_settings.turn_on"); onClicked: password.ok() }
                Button { text: qsTr("btn.cancel"); onClicked: password.close() }
            }
        }
    }
}
