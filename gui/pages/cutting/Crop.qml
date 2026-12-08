import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Manual Crop: a box dragged over the picture, typed to the pixel, kept to a shape.
PageView {
    id: root
    subtitle: qsTr("crop.subtitle")
    readonly property bool loaded: page.video.w > 0
    readonly property bool wide: width > 1000

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        Hint { text: page.infoText; visible: text !== ""; font.family: Ui.mono; Layout.fillWidth: true }
        Preview {
            id: pic
            preview: page.parts.preview
            controls: false
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(440, width * 9 / 16)
            BoxOverlay {
                id: overlay
                anchors.fill: parent
                anchors.margins: 1
                visible: root.loaded
                videoWidth: page.video.w
                videoHeight: page.video.h
                boxes: page.boxes
                onPressedAt: function(x, y) { page.press(x, y) }
                onDraggedTo: function(x, y) { page.dragTo(x, y) }
                onReleased: page.release()
                // the picture outside the crop, darkened, and the thirds inside it
                Item {
                    id: shade
                    z: -1
                    anchors.fill: parent
                    readonly property real l: overlay.offX + page.crop.x * overlay.scaleBy
                    readonly property real tp: overlay.offY + page.crop.y * overlay.scaleBy
                    readonly property real r: l + page.crop.w * overlay.scaleBy
                    readonly property real b: tp + page.crop.h * overlay.scaleBy
                    readonly property real farX: overlay.offX + page.video.w * overlay.scaleBy
                    readonly property real farY: overlay.offY + page.video.h * overlay.scaleBy
                    Rectangle { color: "#99000000"; x: overlay.offX; y: overlay.offY; width: shade.farX - x; height: shade.tp - y }
                    Rectangle { color: "#99000000"; x: overlay.offX; y: shade.b; width: shade.farX - x; height: shade.farY - y }
                    Rectangle { color: "#99000000"; x: overlay.offX; y: shade.tp; width: shade.l - x; height: shade.b - shade.tp }
                    Rectangle { color: "#99000000"; x: shade.r; y: shade.tp; width: shade.farX - x; height: shade.b - shade.tp }
                    Repeater {
                        model: [1, 2]
                        delegate: Item {
                            required property int modelData
                            Rectangle { color: "#80FFFFFF"; width: 1; x: shade.l + (shade.r - shade.l) * modelData / 3; y: shade.tp; height: shade.b - shade.tp }
                            Rectangle { color: "#80FFFFFF"; height: 1; y: shade.tp + (shade.b - shade.tp) * modelData / 3; x: shade.l; width: shade.r - shade.l }
                        }
                    }
                }
            }
        }
        CutBar { range: page.parts.timeline; barHeight: 56 }
        Hint { text: qsTr("crop.drag_hint"); Layout.fillWidth: true }
    }

    GridLayout {
        Layout.fillWidth: true
        columns: root.wide ? 2 : 1
        columnSpacing: Ui.s4
        rowSpacing: Ui.s4

        Section {
            iconName: "ratio"
            title: qsTr("crop.aspect_ratio_section")
            Layout.alignment: Qt.AlignTop
            Flow {
                Layout.fillWidth: true
                spacing: Ui.s2
                Repeater {
                    model: page.aspects
                    delegate: Button {
                        required property var modelData
                        small: true
                        text: modelData.text
                        enabled: root.loaded
                        kind: page.vars.aspect_var.value === modelData.value ? "primary" : "normal"
                        onClicked: page.vars.aspect_var.value = modelData.value
                    }
                }
            }
        }

        Section {
            iconName: "crop"
            title: qsTr("crop.crop_region_section")
            Layout.alignment: Qt.AlignTop
            GridLayout {
                columns: 4
                columnSpacing: Ui.s2
                rowSpacing: Ui.s2
                Label { text: "X" }
                Field { variable: page.vars._cx; implicitWidth: 90; mono: true; onEditingFinished: page.typed() }
                Label { text: "Y" }
                Field { variable: page.vars._cy; implicitWidth: 90; mono: true; onEditingFinished: page.typed() }
                Label { text: qsTr("crop.width") }
                Field { variable: page.vars._cw; implicitWidth: 90; mono: true; onEditingFinished: page.typed() }
                Label { text: qsTr("crop.height") }
                Field { variable: page.vars._ch; implicitWidth: 90; mono: true; onEditingFinished: page.typed() }
            }
            Flow {
                Layout.fillWidth: true
                spacing: Ui.s2
                enabled: root.loaded
                Button { iconName: "rotate-ccw"; text: qsTr("snapshot.reset"); onClicked: page.reset() }
                Button {
                    iconName: page.detecting ? "loader" : "scan"
                    text: page.detecting ? qsTr("crop.detecting") : qsTr("crop.detect_black_bars")
                    enabled: !page.detecting
                    onClicked: page.detectBars()
                }
            }
        }

        Section {
            iconName: "scaling"
            title: qsTr("crop.scale_output_section")
            Layout.alignment: Qt.AlignTop
            Radio { text: qsTr("crop.keep_the_cropped_size"); variable: page.vars.scale_var; value: "keep" }
            RowLayout {
                spacing: Ui.s2
                Radio { text: qsTr("crop.scale_to"); variable: page.vars.scale_var; value: "scale" }
                Field { variable: page.vars.sw_var; implicitWidth: 80; mono: true; enabled: page.vars.scale_var.value === "scale" }
                Label { text: "×" }
                Field { variable: page.vars.sh_var; implicitWidth: 80; mono: true; enabled: page.vars.scale_var.value === "scale" }
            }
        }

        Section {
            iconName: "move"
            title: qsTr("crop.pan_section")
            Layout.alignment: Qt.AlignTop
            Check { text: qsTr("crop.pan_on"); variable: page.panVars.on }
            RowLayout {
                spacing: Ui.s3
                enabled: page.panVars.on.value
                Label { text: qsTr("crop.pan_placing") }
                Radio { text: qsTr("crop.pan_start"); variable: page.panVars.which; value: "start" }
                Radio { text: qsTr("crop.pan_end"); variable: page.panVars.which; value: "end" }
            }
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("crop.export_button"); iconName: "crop" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 4 }
}
