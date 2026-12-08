import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as B
import WbCore
import Wb

// Green Screen Keyer: a backdrop keyed out, the subject put over something else.
PageView {
    id: root
    subtitle: qsTr("green_key.subtitle")
    readonly property string bg: page.bgKind
    property bool picking: false

    Section {
        iconName: "files"
        title: qsTr("section.input_files")
        FileRow { box: page.parts.src_row; label: qsTr("green_key.foreground_label"); labelWidth: 230 }
        FormRow {
            label: qsTr("green_key.background")
            labelWidth: 230
            Choice { variable: page.vars.bg_mode; model: page.lists.backgrounds }
            ColourButton { colour: page.parts.bg_swatch; visible: root.bg === "color" }
            Item { Layout.fillWidth: true }
        }
        FileRow { box: page.parts.bg_row; label: qsTr("green_key.background_label"); labelWidth: 230; visible: root.bg === "file" }
        Check { text: qsTr("green_key.loop_bg_checkbox"); variable: page.vars.loop_var; visible: root.bg === "file" }
        Hint { text: qsTr("green_key.transparent_output_save_as_mov_prores_4444"); visible: root.bg === "alpha"; Layout.fillWidth: true }
    }

    Section {
        // the picture; with the eyedropper on, a click takes the key colour from it
        Item {
            Layout.fillWidth: true
            implicitHeight: compareView.implicitHeight
            CompareView {
                id: compareView
                width: parent.width
                compare: page.parts.compare
                beforeLabel: qsTr("preview.before")
                afterLabel: qsTr("green_key.result")
            }
            MouseArea {
                visible: root.picking
                width: compareView.width
                height: compareView.viewHeight
                cursorShape: Qt.CrossCursor
                onClicked: function(m) {
                    page.eyedrop(m.x, m.y, width, height)
                    root.picking = false
                }
            }
            Rectangle {
                visible: root.picking
                anchors.horizontalCenter: parent.horizontalCenter
                y: Ui.s2
                width: pickTip.implicitWidth + Ui.s4
                height: 26
                radius: 13
                color: "#C0000000"
                Text {
                    id: pickTip
                    anchors.centerIn: parent
                    text: qsTr("green_key.before_click_to_pick_the_key_colour")
                    color: "white"
                    font.pixelSize: Ui.textSmall
                }
            }
        }
    }

    Section {
        iconName: "pipette"
        title: qsTr("green_key.key_options_section")
        FormRow {
            label: qsTr("sync.method_label")
            labelWidth: 150
            Choice { variable: page.vars.method_var; model: page.lists.methods; Layout.preferredWidth: 380 }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("green_key.key_colour_label")
            labelWidth: 150
            ColourButton { colour: page.parts.swatch }
            Button {
                small: true
                iconName: "pipette"
                kind: root.picking ? "primary" : "normal"
                text: qsTr("green_key.eyedropper")
                onClicked: root.picking = !root.picking
                B.ToolTip.visible: hovered
                B.ToolTip.text: qsTr("green_key.before_click_to_pick_the_key_colour")
            }
            Button { small: true; iconName: "scan-search"; text: qsTr("green_key.auto_detect"); onClicked: page.auto_detect() }
            Item { Layout.fillWidth: true }
        }
        GridLayout {
            Layout.fillWidth: true
            columns: 2
            columnSpacing: Ui.s5
            rowSpacing: Ui.s1
            Slider { Layout.fillWidth: true; label: qsTr("green_key.similarity_label"); variable: page.vars.sim_var; from: 0; to: 0.6; step: 0.005; decimals: 3 }
            Slider { Layout.fillWidth: true; label: qsTr("green_key.blend_label"); variable: page.vars.blend_var; from: 0; to: 0.5; step: 0.005; decimals: 3 }
            Hint { text: qsTr("green_key.similarity_hint"); Layout.fillWidth: true }
            Hint { text: qsTr("green_key.blend_hint"); Layout.fillWidth: true }
            Slider { Layout.fillWidth: true; Layout.topMargin: Ui.s2; label: qsTr("green_key.shrink_edge"); variable: page.vars.shrink_var; from: 0; to: page.lists.shrinkMax; step: 1 }
            Slider { Layout.fillWidth: true; Layout.topMargin: Ui.s2; label: qsTr("green_key.soften_edge"); variable: page.vars.soften_var; from: 0; to: 6; step: 0.25 }
            Hint { text: qsTr("green_key.shrink_edge_hint"); Layout.fillWidth: true }
            Hint { text: qsTr("green_key.soften_edge_hint"); Layout.fillWidth: true }
        }
        Check { text: qsTr("green_key.remove_colour_spill_from_the_subject_green"); variable: page.vars.despill_var }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("green_key.composite_button"); iconName: "layers" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 6 }
}
