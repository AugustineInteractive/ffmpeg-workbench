import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Auto-Cropper: black bars found and cut off; what goes is shaded before, the
// cropped picture shown after.
PageView {
    id: root
    subtitle: qsTr("toolinfo.auto_cropper")

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Icon { name: page.detecting ? "loader" : "scan"; size: 16; color: Skin.c.accent; visible: page.result !== "" }
            Label { text: page.result; color: Skin.c.accent; font.weight: Font.DemiBold; Layout.fillWidth: true }
            Button {
                small: true
                iconName: "search"
                text: qsTr("auto_cropper.detect_again")
                enabled: !page.detecting && page.parts.src_row.text !== ""
                onClicked: page.detect()
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Layout.preferredHeight: 300
            spacing: Ui.s2
            Preview {
                id: before
                Layout.fillWidth: true; Layout.fillHeight: true
                preview: page.parts.compare.before
                controls: false
                BarsOverlay { anchors.fill: parent; keep: page.keep; removedText: qsTr("auto_cropper.removed") }
                Tag { anchors.left: parent.left; anchors.top: parent.top; anchors.margins: Ui.s2; text: qsTr("preview.before") }
            }
            Preview {
                Layout.fillWidth: true; Layout.fillHeight: true
                preview: page.parts.compare.after
                controls: false
                color: Skin.c.window
                Tag { anchors.right: parent.right; anchors.top: parent.top; anchors.margins: Ui.s2; text: qsTr("auto_cropper.cropped"); accent: true }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button {
                iconName: page.parts.compare.isPlaying ? "square" : "play"
                text: page.parts.compare.isPlaying ? qsTr("preview.stop_live") : qsTr("preview.play_live")
                enabled: page.parts.compare.length > 0
                onClicked: page.parts.compare.toggle_play()
            }
            B.Slider {
                id: pos
                Layout.fillWidth: true
                from: 0
                to: Math.max(0.01, page.parts.compare.length)
                value: page.parts.compare.at
                enabled: page.parts.compare.length > 0
                onMoved: page.parts.compare.seek(value)
                background: Rectangle {
                    x: pos.leftPadding; y: pos.topPadding + pos.availableHeight / 2 - 2
                    width: pos.availableWidth; height: 4; radius: 2; color: Skin.c.line
                    Rectangle { width: pos.visualPosition * parent.width; height: 4; radius: 2; color: Skin.c.accent }
                }
                handle: Rectangle {
                    x: pos.leftPadding + pos.visualPosition * (pos.availableWidth - width)
                    y: pos.topPadding + pos.availableHeight / 2 - 7
                    width: 14; height: 14; radius: 7; color: Skin.c.text
                }
            }
            Text { text: Tools.clock(page.parts.compare.at); color: Skin.c.textDim; font.family: Ui.mono; font.pixelSize: Ui.textSmall }
        }
    }

    Section {
        iconName: "crop"
        title: qsTr("auto_cropper.trim_edges")
        FormRow {
            label: qsTr("auto_cropper.trim_edges")
            Field { variable: page.vars.edge_var; implicitWidth: 80; mono: true }
            Hint { text: qsTr("auto_cropper.trim_edges_hint"); Layout.fillWidth: true }
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("auto_cropper.remove_bars"); iconName: "crop" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
