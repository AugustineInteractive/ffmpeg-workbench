import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// How a section's last change went (a part's status and tone).
RowLayout {
    id: root
    property var part: null
    readonly property string tone: part ? part.tone : ""
    visible: part !== null && part.status !== ""
    Layout.fillWidth: true
    spacing: Ui.s2
    Icon {
        name: root.tone === "ok" ? "circle-check" : root.tone === "bad" ? "circle-alert" : "info"
        size: 15
        color: root.tone === "ok" ? Skin.c.ok : root.tone === "bad" ? Skin.c.bad : Skin.c.textDim
        Layout.alignment: Qt.AlignTop
    }
    Label {
        text: root.part ? root.part.status : ""
        color: root.tone === "ok" ? Skin.c.ok : root.tone === "bad" ? Skin.c.bad : Skin.c.textDim
        font.pixelSize: Ui.textSmall
        Layout.fillWidth: true
    }
}
