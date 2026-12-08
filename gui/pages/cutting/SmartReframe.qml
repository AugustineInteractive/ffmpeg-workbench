import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Smart Reframe: landscape to vertical or square, the window following the action.
PageView {
    id: root
    subtitle: qsTr("toolinfo.smart_reframe")

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        Preview {
            preview: page.parts.preview
            visible: page.parts.preview.source !== ""
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(380, width * 9 / 16)
            BoxOverlay {
                anchors.fill: parent
                anchors.margins: 1
                videoWidth: page.video.w
                videoHeight: page.video.h
                boxes: page.boxes
                handles: false
                onPressedAt: function(x, y) { page.press(x, y) }
                onDraggedTo: function(x, y) { page.dragTo(x, y) }
                onReleased: page.release()
            }
        }
    }

    Section {
        iconName: "focus"
        title: qsTr("smart_reframe.reframe")
        FormRow {
            label: qsTr("smart_reframe.shape")
            Choice { variable: page.vars.ratio_var; model: page.ratioChoices; Layout.preferredWidth: 320 }
        }
        FormRow {
            label: qsTr("smart_reframe.output_size")
            Field { variable: page.vars.ow_var; implicitWidth: 76; mono: true }
            Label { text: "×" }
            Field { variable: page.vars.oh_var; implicitWidth: 76; mono: true }
        }
        FormRow {
            label: qsTr("smart_reframe.camera")
            Choice { variable: page.vars.mode_var; model: page.modeChoices; Layout.fillWidth: true; Layout.preferredWidth: 200 }
        }
        GridLayout {
            visible: page.fixedPlace
            Layout.fillWidth: true
            columns: 2
            columnSpacing: Ui.s5
            Slider { Layout.fillWidth: true; label: qsTr("smart_reframe.left_to_right"); variable: page.vars.across_var; from: 0; to: 100; suffix: "%" }
            Slider { Layout.fillWidth: true; label: qsTr("smart_reframe.top_to_bottom"); variable: page.vars.down_var; from: 0; to: 100; suffix: "%" }
        }
        Hint { visible: page.fixedPlace; text: qsTr("smart_reframe.drag_hint"); Layout.fillWidth: true }
        Hint { text: qsTr("smart_reframe.tracking_analyses_the_whole_clip_first_about"); Layout.fillWidth: true }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("smart_reframe.reframe_2"); iconName: "focus" }
    LogView { Layout.fillWidth: true; log: page.log }
}
