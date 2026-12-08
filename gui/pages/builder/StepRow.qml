import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// One step of the Builder's list: its number, its tool, what it does (or
// what's wrong), and Settings / up / down / copy / remove.
Rectangle {
    id: root
    required property var step       // a row of page.stepRows
    required property int count      // how many steps there are
    property var page: null
    Layout.fillWidth: true
    implicitHeight: row.implicitHeight + Ui.s2 * 2
    radius: Ui.radiusSmall
    color: hover.hovered ? Skin.c.cardHover : Skin.c.raised
    border.color: step.problem ? Skin.c.bad : Skin.c.line
    HoverHandler { id: hover }

    RowLayout {
        id: row
        anchors.fill: parent
        anchors.leftMargin: Ui.s3
        anchors.rightMargin: Ui.s2
        spacing: Ui.s3
        Rectangle {
            width: 26; height: 26; radius: 13
            color: Skin.c.accentSoft
            Text {
                anchors.centerIn: parent
                text: root.step.n
                color: Skin.c.accent
                font.pixelSize: Ui.textSmall
                font.weight: Font.Bold
            }
        }
        Icon { name: root.step.icon; size: 18; color: Skin.c.accent }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 0
            Label { text: root.step.name; font.weight: Font.DemiBold; Layout.fillWidth: true; elide: Text.ElideRight; wrapMode: Text.NoWrap }
            Hint {
                text: root.step.summary
                color: root.step.problem ? Skin.c.bad : Skin.c.textDim
                Layout.fillWidth: true
                elide: Text.ElideRight
                wrapMode: Text.NoWrap
            }
        }
        Rectangle {
            visible: root.step.check
            implicitWidth: checkRow.implicitWidth + Ui.s3
            implicitHeight: 24
            radius: 12
            color: Skin.c.warnSoft
            HoverHandler { id: checkHover }
            Row {
                id: checkRow
                anchors.centerIn: parent
                spacing: 4
                Icon { name: "triangle-alert"; size: 13; color: Skin.c.warn; anchors.verticalCenter: parent.verticalCenter }
                Text { text: qsTr("builder.check"); color: Skin.c.warn; font.pixelSize: Ui.textSmall; font.weight: Font.DemiBold }
            }
            B.ToolTip.visible: checkHover.hovered
            B.ToolTip.text: qsTr("builder.check_tip")
            B.ToolTip.delay: 300
        }
        Button {
            small: true
            iconName: "settings-2"
            text: qsTr("builder.settings")
            onClicked: root.page.settings(root.step.uid)
        }
        Button {
            small: true; kind: "ghost"; iconName: "arrow-up"
            enabled: root.step.n > 1
            B.ToolTip.text: qsTr("builder.tip_up")
            Accessible.name: B.ToolTip.text
            onClicked: root.page.move(root.step.uid, -1)
        }
        Button {
            small: true; kind: "ghost"; iconName: "arrow-down"
            enabled: root.step.n < root.count
            B.ToolTip.text: qsTr("builder.tip_down")
            Accessible.name: B.ToolTip.text
            onClicked: root.page.move(root.step.uid, 1)
        }
        Button {
            small: true; kind: "ghost"; iconName: "copy"
            B.ToolTip.text: qsTr("builder.tip_copy")
            Accessible.name: B.ToolTip.text
            onClicked: root.page.copy(root.step.uid)
        }
        Button {
            small: true; kind: "ghost"; iconName: "trash-2"
            B.ToolTip.text: qsTr("builder.tip_remove")
            Accessible.name: B.ToolTip.text
            onClicked: root.page.remove(root.step.uid)
        }
    }
}
