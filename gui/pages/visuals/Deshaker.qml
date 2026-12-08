import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Deshaker: shaky footage steadied (vid.stab's two passes).
PageView {
    id: root
    subtitle: qsTr("deshaker.subtitle")

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        Preview { preview: page.parts.preview; Layout.fillWidth: true; Layout.preferredHeight: 300 }
    }

    Section {
        iconName: "vibrate"
        title: qsTr("deshaker.options_section")
        GridLayout {
            Layout.fillWidth: true
            columns: root.width > 860 ? 3 : 1
            columnSpacing: Ui.s5
            rowSpacing: Ui.s3
            ColumnLayout {
                Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop
                Slider { Layout.fillWidth: true; label: qsTr("deshaker.smoothing_label"); variable: page.vars.smooth_var; from: 1; to: 60 }
                Hint { Layout.fillWidth: true; text: qsTr("deshaker.frames_averaged_each_way_higher_steadier_floatie") }
            }
            ColumnLayout {
                Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop
                Slider { Layout.fillWidth: true; label: qsTr("deshaker.shake_detect_label"); variable: page.vars.shake_var; from: 1; to: 10 }
                Hint { Layout.fillWidth: true; text: qsTr("deshaker.how_shaky_the_footage_is_1_a") }
            }
            ColumnLayout {
                Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop
                Slider { Layout.fillWidth: true; label: qsTr("deshaker.accuracy_label"); variable: page.vars.accuracy_var; from: 1; to: 15 }
                Hint { Layout.fillWidth: true; text: qsTr("deshaker.detection_accuracy_15_best_slower_analysis") }
            }
        }
        FormRow {
            label: qsTr("zoom.zoom"); labelWidth: 150
            Choice { variable: page.vars.zoom_mode; model: page.zoomChoices; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("deshaker.extra_zoom"); labelWidth: 150
            Field { variable: page.vars.zoom_var; implicitWidth: 90 }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("deshaker.edges"); labelWidth: 150
            Choice { variable: page.vars.edge_var; model: page.edgeChoices; Layout.fillWidth: true }
        }
        Check { text: qsTr("deshaker.tripod_mode_lock_the_frame_completely_for"); variable: page.vars.tripod_var; Layout.fillWidth: true }
        Check { text: qsTr("deshaker.light_sharpening_after_stabilising_recommended"); variable: page.vars.sharpen_var; Layout.fillWidth: true }
        Check { text: qsTr("deshaker.comparison_video_original_stabilised_side_by_sid"); variable: page.vars.compare_var; Layout.fillWidth: true }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("deshaker.stabilise_button"); iconName: "vibrate" }
    Hint { text: page.status; visible: text !== "" && page.job.busy; Layout.fillWidth: true }
    LogView { Layout.fillWidth: true; log: page.log }
}
