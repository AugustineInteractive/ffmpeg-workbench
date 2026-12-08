import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Deinterlace: comb lines gone, interlaced video made progressive.
PageView {
    id: root
    subtitle: qsTr("deinterlace.remove_the_comb_lines_from_interlaced_video")

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        Hint { text: page.infoText; visible: text !== ""; Layout.fillWidth: true }
        // does it really need deinterlacing? (files often say wrongly)
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s3
            Button {
                small: true
                iconName: page.checking ? "loader" : "scan-search"
                text: qsTr("deinterlace.check")
                enabled: !page.checking
                onClicked: page.check_fields()
            }
            Label { text: page.checkText; dim: true; Layout.fillWidth: true; font.pixelSize: Ui.textSmall }
        }
        CompareView { compare: page.parts.compare; afterLabel: qsTr("deinterlace.deinterlaced") }
    }

    Section {
        iconName: "waves"
        title: qsTr("deinterlace.deinterlace")
        FormRow {
            label: qsTr("beat_sync.lbl_mode")
            Choice { variable: page.vars.mode_var; model: page.lists.modes; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("sync.method_label")
            Choice { variable: page.vars.engine_var; model: page.lists.engines }
        }
        FormRow {
            label: qsTr("deinterlace.field_order")
            Choice { variable: page.vars.order_var; model: page.lists.orders }
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("deinterlace.deinterlace_2"); iconName: "waves" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
