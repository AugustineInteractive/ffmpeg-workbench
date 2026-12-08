import QtQuick
import QtQuick.Controls.Basic as B
import WbCore

// kind: "normal", "primary" (the page's main action), "danger", "ghost" (no box)
B.Button {
    id: root
    property string kind: "normal"
    property string iconName: ""
    property bool small: false
    readonly property bool _filled: kind === "primary" || kind === "danger"
    readonly property color _base: kind === "primary" ? Skin.c.accent
                                  : kind === "danger" ? Skin.c.bad
                                  : kind === "ghost" ? "transparent" : Skin.c.raised
    readonly property color _fg: !enabled ? Skin.c.textDim
                                : _filled ? Skin.c.textOnAccent : Skin.c.text

    implicitHeight: small ? 28 : Ui.control
    implicitWidth: Math.max(small ? 28 : Ui.control, row.implicitWidth + (text === "" ? 14 : (small ? 20 : 28)))
    font.pixelSize: small ? Ui.textSmall : Ui.text
    font.weight: _filled ? Font.DemiBold : Font.Normal
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus

    contentItem: Item {
        implicitWidth: row.implicitWidth
        implicitHeight: row.implicitHeight
        Row {
            id: row
            anchors.centerIn: parent
            spacing: Ui.s2
            Icon {
                name: root.iconName
                size: root.small ? 14 : 16
                color: root._fg
                anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                text: root.text
                visible: text !== ""
                font: root.font
                color: root._fg
                anchors.verticalCenter: parent.verticalCenter
                elide: Text.ElideRight
            }
        }
    }
    background: Rectangle {
        radius: Ui.radiusSmall
        color: !root.enabled ? (root._filled ? Qt.darker(root._base, 1.6) : root._base)
             : root.down ? (root._filled ? Skin.c.accentPress : Skin.c.lineStrong)
             : root.hovered ? (root.kind === "primary" ? Skin.c.accentHover
                              : root.kind === "danger" ? Qt.lighter(root._base, 1.1)
                              : Skin.c.cardHover === root._base ? Skin.c.lineStrong : Skin.c.line)
             : root._base
        opacity: root.enabled ? 1 : 0.55
        border.width: root.visualFocus ? 2 : (root.kind === "normal" ? 1 : 0)
        border.color: root.visualFocus ? Skin.c.focus : Skin.c.line
        Behavior on color { ColorAnimation { duration: Ui.quick } }
    }
    B.ToolTip.visible: hovered && B.ToolTip.text !== ""
    B.ToolTip.delay: 600
}
