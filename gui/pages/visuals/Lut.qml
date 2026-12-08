import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// LUT Applicator: a built-in look or a LUT file, blended at any strength.
PageView {
    id: root
    subtitle: qsTr("lut.subtitle")
    headerExtra: Button { iconName: "dices"; text: qsTr("common.surprise_me"); onClicked: page.surprise() }

    readonly property bool usesFile: page.vars.look_var.value === page.lookChoices[0]

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("lut.video_label") }
        CompareView { compare: page.parts.compare; afterLabel: qsTr("lut.with_lut") }
    }

    Section {
        iconName: "swatch-book"
        title: qsTr("lut.look")
        Choice { variable: page.vars.look_var; model: page.lookChoices; Layout.fillWidth: true }
        FileRow {
            box: page.parts.lut_row
            label: qsTr("lut.lut_label")
            labelWidth: 190
            enabled: root.usesFile
            opacity: enabled ? 1 : 0.45
        }
        Hint { text: qsTr("lut.3d_1d_cube_3dl_dat_m3d_csp"); Layout.fillWidth: true }
        FileRow { box: page.parts.first_row; label: qsTr("lut.first_label"); labelWidth: 190 }
        Hint { text: qsTr("lut.first_hint"); Layout.fillWidth: true }
    }

    Section {
        iconName: "palette"
        title: qsTr("lut.application_section")
        Slider {
            Layout.fillWidth: true
            label: qsTr("lut.intensity_label")
            variable: page.vars.intensity_var; from: 0; to: 1; step: 0.01
        }
        FormRow {
            label: qsTr("lut.interpolation_label")
            labelWidth: 150
            Choice { variable: page.vars.interp_var; model: page.interpChoices }
            Hint { text: qsTr("lut.interpolation_hint").trim(); Layout.fillWidth: true }
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("lut.apply_button"); iconName: "palette" }
    LogView { Layout.fillWidth: true; log: page.log }
}
