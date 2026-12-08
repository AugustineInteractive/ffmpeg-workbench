import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// The app's questions and messages (gui/kit/dialogs.py waits for the answer).
B.Popup {
    id: root
    property string kind: "info"
    property string heading: ""
    property string body: ""
    property var buttons: []
    property int answered: -1
    property bool typing: false
    parent: B.Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(520, parent.width - 80)
    modal: true
    focus: true
    padding: Ui.s5
    closePolicy: B.Popup.CloseOnEscape
    onClosed: typing ? Messages.answerText(answered, input.text) : Messages.answer(answered)

    Connections {
        target: Messages
        function onRequest(kind, title, text, buttons) {
            root.typing = false
            root.kind = kind; root.heading = title; root.body = text; root.buttons = buttons
            root.answered = -1
            root.open()
        }
        function onTextRequest(title, text, initial) {
            root.typing = true
            root.kind = "input"; root.heading = title; root.body = text
            root.buttons = [qsTr("btn.ok"), qsTr("btn.cancel")]
            input.text = initial
            root.answered = -1
            root.open()
            input.forceActiveFocus(); input.selectAll()
        }
    }
    function choose(i) { answered = i; close() }

    B.Overlay.modal: Rectangle { color: "#99000000" }
    background: Rectangle {
        radius: Ui.radiusLarge
        color: Skin.c.raised
        border.color: Skin.c.lineStrong
    }
    enter: Transition {
        NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Ui.quick }
        NumberAnimation { property: "scale"; from: 0.96; to: 1; duration: Ui.quick; easing.type: Easing.OutCubic }
    }
    contentItem: ColumnLayout {
        spacing: Ui.s4
        RowLayout {
            spacing: Ui.s3
            Layout.fillWidth: true
            Icon {
                Layout.alignment: Qt.AlignTop
                size: 24
                name: root.kind === "error" ? "circle-x" : root.kind === "warning" ? "triangle-alert"
                    : root.kind === "question" ? "circle-help" : root.kind === "input" ? "pencil" : "info"
                color: root.kind === "error" ? Skin.c.bad : root.kind === "warning" ? Skin.c.warn : Skin.c.accent
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: Ui.s2
                Heading { text: root.heading; Layout.fillWidth: true; visible: text !== "" }
                B.ScrollView {
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.min(bodyText.implicitHeight, 360)
                    clip: true
                    TextEdit {
                        id: bodyText
                        visible: text !== ""
                        width: parent.width
                        text: root.body
                        readOnly: true
                        selectByMouse: true
                        wrapMode: TextEdit.Wrap
                        color: Skin.c.text
                        font.pixelSize: Ui.text
                    }
                }
            }
        }
        Field {
            id: input
            visible: root.typing
            Layout.fillWidth: true
            onAccepted: root.choose(0)
        }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: Ui.s2
            Repeater {
                model: root.buttons
                delegate: Button {
                    required property var modelData
                    required property int index
                    text: modelData
                    kind: index === 0 ? (root.kind === "error" && root.buttons.length > 1 ? "danger" : "primary") : "normal"
                    focus: index === 0
                    onClicked: root.choose(index)
                    Keys.onReturnPressed: root.choose(index)
                }
            }
        }
    }
}
