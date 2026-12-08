import QtQuick
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Animated Zoom: punch-ins, Ken Burns, keyframed pans and pulses.
PageView {
    id: root
    subtitle: qsTr("toolinfo.zoom")
    readonly property string mode: {
        for (var i = 0; i < page.modeChoices.length; ++i)
            if (page.modeChoices[i].value === page.vars.mode_var.value) return page.modeChoices[i].code
        return "punch"
    }

    component Num: Field {
        property string key: ""
        variable: page.fieldVars[key]
        implicitWidth: 70
        mono: true
    }
    component At: MomentField { property string key: ""; moment: page.timeFields[key]; fieldWidth: 96 }
    component Words: Label { dim: true }

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        Preview { preview: page.parts.preview; Layout.fillWidth: true; Layout.preferredHeight: width * 9 / 16 * 0.62 }
        ScrubBar { variable: page.vars.pos_var; length: page.length }
        Hint { text: qsTr("zoom.move_the_slider_to_see_the_zoom"); Layout.fillWidth: true }
    }

    Section {
        iconName: "zoom-in"
        title: qsTr("zoom.move").trim()
        Choice { variable: page.vars.mode_var; model: page.modeChoices; Layout.fillWidth: true }

        // punch-in
        ColumnLayout {
            visible: root.mode === "punch"
            spacing: Ui.s2
            Flow {
                Layout.fillWidth: true; spacing: Ui.s2
                Words { text: qsTr("muter.from"); height: Ui.control }
                At { key: "p_start" }
                Words { text: qsTr("time_fields.to"); height: Ui.control }
                At { key: "p_end" }
                Words { text: qsTr("zoom.zoom_2").trim(); height: Ui.control }
                Num { key: "p_zoom" }
            }
            Flow {
                Layout.fillWidth: true; spacing: Ui.s2
                Words { text: qsTr("zoom.keep_in_view_x"); height: Ui.control }
                Num { key: "p_x" }
                Words { text: qsTr("zoom.y_percent"); height: Ui.control }
                Num { key: "p_y" }
            }
        }
        // Ken Burns
        Flow {
            visible: root.mode === "kenburns"
            Layout.fillWidth: true; spacing: Ui.s2
            Choice { variable: page.vars.kb_var; model: page.kbChoices }
            Words { text: qsTr("zoom.zoom_2").trim(); height: Ui.control }
            Num { key: "kb_zoom" }
        }
        // keyframes
        ColumnLayout {
            visible: root.mode === "keyframes"
            spacing: Ui.s2
            Flow {
                Layout.fillWidth: true; spacing: Ui.s2
                Words { text: qsTr("zoom.start_x"); height: Ui.control }
                Num { key: "k_x0" }
                Words { text: qsTr("zoom.y_percent"); height: Ui.control }
                Num { key: "k_y0" }
                Words { text: qsTr("zoom.zoom_3"); height: Ui.control }
                Num { key: "k_z0" }
                Words { text: qsTr("zoom.at"); height: Ui.control }
                At { key: "k_t0" }
            }
            Flow {
                Layout.fillWidth: true; spacing: Ui.s2
                Words { text: qsTr("zoom.end_x_2").replace(/\s+/g, " "); height: Ui.control }
                Num { key: "k_x1" }
                Words { text: qsTr("zoom.y_percent"); height: Ui.control }
                Num { key: "k_y1" }
                Words { text: qsTr("zoom.zoom_3"); height: Ui.control }
                Num { key: "k_z1" }
                Words { text: qsTr("zoom.at"); height: Ui.control }
                At { key: "k_t1" }
                Words { text: qsTr("zoom.empty_the_end"); height: Ui.control }
            }
        }
        // pulse
        ColumnLayout {
            visible: root.mode === "pulse"
            spacing: Ui.s2
            Flow {
                Layout.fillWidth: true; spacing: Ui.s2
                Words { text: qsTr("zoom.at_start"); height: Ui.control }
                At { key: "u_time" }
                Words { text: qsTr("zoom.lasting"); height: Ui.control }
                Num { key: "u_dur" }
                Words { text: qsTr("zoom.s_zoom").replace(/\s+/g, " "); height: Ui.control }
                Num { key: "u_zoom" }
            }
            Flow {
                Layout.fillWidth: true; spacing: Ui.s2
                Words { text: qsTr("zoom.keep_in_view_x"); height: Ui.control }
                Num { key: "u_x" }
                Words { text: qsTr("zoom.y_percent"); height: Ui.control }
                Num { key: "u_y" }
            }
        }

        FormRow {
            label: qsTr("slideshow.motion"); labelWidth: 140
            Choice { variable: page.vars.ease_var; model: page.easeChoices }
            Tag { text: page.engine }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("zoom.shake"); labelWidth: 140
            Slider { variable: page.vars.shake_var; from: 0; to: 10; step: 0.5; label: " "; Layout.preferredWidth: 240 }
            Hint { text: qsTr("zoom.shake_hint"); Layout.fillWidth: true }
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("zoom.render_zoom"); iconName: "zoom-in" }
    LogView { Layout.fillWidth: true; log: page.log }
}
