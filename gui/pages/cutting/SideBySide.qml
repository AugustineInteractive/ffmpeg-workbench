import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Side-by-Side: two to four clips side by side, stacked, in a grid, or wiped.
PageView {
    id: root
    subtitle: qsTr("side_by_side.comparison_reaction_and_before_after_layouts_fro")
    readonly property string layoutCode: page.layoutCodes[page.vars.layout_var.value] || "side"

    Section {
        iconName: "columns-2"
        title: qsTr("beat_sync.clips")
        Repeater {
            model: page.clips
            delegate: ColumnLayout {
                id: clip
                required property var modelData
                Layout.fillWidth: true
                spacing: Ui.s1
                visible: !modelData.grid || root.layoutCode === "grid"
                FileRow { box: clip.modelData.box; label: clip.modelData.title; labelWidth: 130 }
                Flow {
                    Layout.fillWidth: true
                    Layout.leftMargin: 130 + Ui.s2
                    spacing: Ui.s2
                    Label { text: qsTr("side_by_side.label"); height: Ui.control; wrapMode: Text.NoWrap; dim: true }
                    Field { variable: clip.modelData.label; implicitWidth: 140 }
                    Label { text: qsTr("common.speed"); height: Ui.control; wrapMode: Text.NoWrap; dim: true; leftPadding: Ui.s2 }
                    Choice { variable: clip.modelData.speed; model: page.speedChoices; implicitWidth: 100 }
                    Label { text: qsTr("side_by_side.from"); height: Ui.control; wrapMode: Text.NoWrap; dim: true; leftPadding: Ui.s2 }
                    MomentField { moment: clip.modelData.start }
                }
            }
        }
        Hint { text: qsTr("side_by_side.from_tip"); Layout.fillWidth: true }
    }

    Section {
        iconName: "layout-grid"
        title: qsTr("side_by_side.layout")
        FormRow {
            label: qsTr("side_by_side.layout_label")
            Choice { variable: page.vars.layout_var; model: page.layoutChoices }
        }
        FormRow {
            label: qsTr("hard_subber.size_label")
            Choice { variable: page.vars.size_var; model: page.sizeChoices }
        }
        FormRow {
            label: qsTr("slideshow.framing")
            Flow {
                Layout.fillWidth: true
                spacing: Ui.s4
                Check { text: qsTr("side_by_side.fill_cells_crop_instead_of_black_bars"); variable: page.vars.fill_var }
                Check { text: qsTr("side_by_side.divider_line"); variable: page.vars.divider_var }
                Check { text: qsTr("side_by_side.labels"); variable: page.vars.labels_on }
            }
        }
        FormRow {
            visible: root.layoutCode === "wipe"
            label: qsTr("side_by_side.wipe")
            Slider { variable: page.vars.wipe_pos; from: 0.05; to: 0.95; step: 0.05; Layout.fillWidth: true }
            Label { text: qsTr("side_by_side.sweep_every_s_0_fixed") }
            Field { variable: page.vars.wipe_period; implicitWidth: 70; mono: true }
        }
        FormRow {
            label: qsTr("crossfader.audio")
            Choice { variable: page.vars.audio_var; model: page.audioChoices; Layout.preferredWidth: 300 }
        }
        FormRow {
            label: qsTr("collage.length")
            Choice { variable: page.vars.length_var; model: page.lengthChoices; Layout.fillWidth: true; Layout.preferredWidth: 200 }
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("side_by_side.create"); iconName: "columns-2" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
