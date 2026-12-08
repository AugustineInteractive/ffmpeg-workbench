import QtQuick
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Proxy Generator: light copies of camera files, named so editors relink them.
PageView {
    id: root
    subtitle: qsTr("proxy.subtitle")

    Section {
        iconName: "files"
        title: qsTr("section.input_files")
        FileList { list: page.parts.files; addText: qsTr("proxy.add_camera_files") }
    }

    Section {
        iconName: "sliders-horizontal"
        title: qsTr("proxy.proxy_options_section")
        FormRow {
            label: qsTr("proxy.preset_label")
            Choice { variable: page.vars.preset_var; model: page.presetChoices; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("hard_subber.size_label")
            Choice { variable: page.vars.size_var; model: page.sizeChoices }
            Check { text: qsTr("proxy.include_every_audio_track"); variable: page.vars.audio_var; Layout.fillWidth: true }
        }
        Check { text: qsTr("proxy.burn_in"); variable: page.vars.burn_in_var; Layout.fillWidth: true }
        Check { text: qsTr("proxy.skip_existing"); variable: page.vars.skip_var; Layout.fillWidth: true }
    }

    Section {
        iconName: "folder-output"
        title: qsTr("common.output")
        Radio { text: qsTr("proxy.same_name_in_a_proxy_folder_next"); variable: page.vars.place_var; value: "folder"; Layout.fillWidth: true }
        RowLayout {
            spacing: Ui.s2
            Radio { text: qsTr("proxy.next_to_the_originals_with_the_suffix"); variable: page.vars.place_var; value: "suffix" }
            Field {
                variable: page.vars.suffix_var
                implicitWidth: 120
                mono: true
                enabled: page.vars.place_var.value === "suffix"
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Radio { text: qsTr("proxy.in_this_folder"); variable: page.vars.place_var; value: "dir" }
            FileRow {
                box: page.parts._dir_row
                enabled: page.vars.place_var.value === "dir"
                opacity: enabled ? 1 : 0.5
            }
        }
    }

    RenderButton { page: root.page; text: qsTr("proxy.render_button"); iconName: "layers" }
    LogView { Layout.fillWidth: true; log: page.log }
}
