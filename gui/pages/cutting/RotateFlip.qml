import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// Rotate & Flip: sideways phone videos the right way up, mirrored, straightened.
PageView {
    id: root
    subtitle: qsTr("rotate_flip.subtitle")
    readonly property bool lossless: page.vars.lossless_var.value

    Section {
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            FileRow { box: page.parts.src_row; label: qsTr("common.source_video"); Layout.fillWidth: true }
            Button {
                Layout.alignment: Qt.AlignTop
                iconName: "files"
                text: qsTr("rotate_flip.several")
                B.ToolTip.text: qsTr("rotate_flip.several_tip")
                onClicked: page.renderMany()
            }
        }
        Hint { text: page.infoText; visible: text !== ""; Layout.fillWidth: true }
        CompareView { compare: page.parts.compare }
    }

    Section {
        iconName: "rotate-cw"
        title: qsTr("rotate_flip.rotation_section")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Repeater {
                model: page.rotations
                delegate: Button {
                    required property var modelData
                    text: modelData.text
                    kind: page.vars.rot_var.value === modelData.value ? "primary" : "normal"
                    onClicked: page.vars.rot_var.value = modelData.value
                }
            }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s5
            Check { text: qsTr("rotate_flip.mirror_left_right"); variable: page.vars.hflip_var }
            Check { text: qsTr("rotate_flip.flip_upside_down"); variable: page.vars.vflip_var }
        }
        Slider {
            Layout.fillWidth: true
            label: qsTr("rotate_flip.straighten")
            variable: page.vars.tilt_var; from: -10; to: 10; step: 0.1
            suffix: "°"
        }
        Hint { text: qsTr("rotate_flip.straighten_hint"); Layout.fillWidth: true }
    }

    Section {
        iconName: "settings-2"
        title: qsTr("voice_isolation.method")
        Radio { text: qsTr("rotate_flip.lossless_change_the_orientation_flag_only_instan"); variable: page.vars.lossless_var; value: true }
        Radio { text: qsTr("rotate_flip.re_encode_rotate_the_pixels_for_software"); variable: page.vars.lossless_var; value: false }
    }

    OutputSection { encoder: root.lossless ? null : page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("rotate_flip.apply"); iconName: "rotate-cw" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
