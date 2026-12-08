import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore

// Every tool page: its header (icon, name, what it's for, presets) and its
// settings below, scrolling, at a comfortable width.
//   PageView { page: root.page; ...Sections... }
B.ScrollView {
    id: root
    property var page: null
    property string title: page ? Tools.title(page.tool) : ""
    property string subtitle: ""
    property string iconName: page ? Tools.icon(page.tool) : ""
    property alias headerExtra: extra.data
    default property alias content: body.data
    property int maxWidth: Ui.pageWidth
    contentWidth: availableWidth
    clip: true
    B.ScrollBar.horizontal.policy: B.ScrollBar.AlwaysOff

    Item {
        width: root.availableWidth
        implicitHeight: outer.implicitHeight + Ui.s6 * 2
        ColumnLayout {
            id: outer
            width: Math.min(root.maxWidth, root.availableWidth - Ui.s6 * 2)
            x: (parent.width - width) / 2
            y: Ui.s5
            spacing: Ui.s4

            // header
            RowLayout {
                Layout.fillWidth: true
                spacing: Ui.s3
                Rectangle {
                    width: 44; height: 44; radius: 12
                    color: Skin.c.accentSoft
                    Icon { anchors.centerIn: parent; name: root.iconName; size: 24; color: Skin.c.accent }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    Text {
                        text: root.title
                        color: Skin.c.text
                        font.pixelSize: Ui.title
                        font.weight: Font.Bold
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                    }
                    Hint { text: root.subtitle; visible: text !== ""; Layout.fillWidth: true; font.pixelSize: Ui.text }
                }
                RowLayout { id: extra; spacing: Ui.s2 }
                PresetsButton { presets: root.page && root.page.parts.my_presets ? root.page.parts.my_presets : null }
            }
            ColumnLayout {
                id: body
                Layout.fillWidth: true
                spacing: Ui.s4
            }
        }
    }
}
