import QtQuick
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Special Effects: every effect in one browser; the chosen one below it.
PageView {
    id: root
    subtitle: qsTr("effects.top_youtube_social_media_effects")
    headerExtra: Button { iconName: "dices"; text: qsTr("common.surprise_me"); onClicked: page.surprise() }
    readonly property var lab: page.lab
    readonly property var fx: page.effect

    Section {
        iconName: "wand-sparkles"
        title: qsTr("effects.effects")
        EffectBrowser {
            catalog: page.catalog
            chosen: page.chosen
            onPicked: function(key) { page.choose(key) }
        }
    }

    // the chosen effect: what it is, its source, its picture
    Section {
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s3
            Rectangle {
                width: 40; height: 40; radius: 10
                color: Skin.c.accentSoft
                Icon { anchors.centerIn: parent; name: "sparkles"; size: 20; color: Skin.c.accent }
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                Heading { text: page.isLab ? root.lab.heading : root.fx.heading; Layout.fillWidth: true }
                Hint { text: page.isLab ? root.lab.about : root.fx.about; Layout.fillWidth: true; font.pixelSize: Ui.text }
            }
        }
        FileRow { box: page.isLab ? root.lab.parts.src_row : root.fx.source; label: qsTr("common.source_video") }
        CompareView { visible: page.isLab; compare: root.lab.parts.compare }
        Preview {
            visible: !page.isLab
            preview: page.parts.preview
            Layout.fillWidth: true
            Layout.preferredHeight: Math.round(width * 9 / 16 * 0.55)
        }
    }

    // a lab effect: its own settings, then where and how strongly
    Section {
        visible: page.isLab
        iconName: "sliders-horizontal"
        title: qsTr("section.options")
        Hint { visible: root.lab.params.length === 0; text: qsTr("fxlab.no_settings") }
        GridLayout {
            Layout.fillWidth: true
            columns: root.width > 860 ? 2 : 1
            columnSpacing: Ui.s5
            rowSpacing: Ui.s3
            Repeater {
                model: root.lab.params
                delegate: Loader {
                    id: param
                    required property var modelData
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    sourceComponent: modelData.kind === "number" ? number : modelData.kind === "choice" ? choice : colour
                    Component {
                        id: number
                        Slider {
                            label: param.modelData.label
                            variable: param.modelData.setting
                            from: param.modelData.lo; to: param.modelData.hi; step: param.modelData.step
                        }
                    }
                    Component {
                        id: choice
                        ColumnLayout {
                            spacing: 2
                            Label { text: param.modelData.label }
                            Choice { variable: param.modelData.setting; model: param.modelData.choices; Layout.fillWidth: true }
                        }
                    }
                    Component {
                        id: colour
                        RowLayout {
                            spacing: Ui.s2
                            Label { text: param.modelData.label; Layout.fillWidth: true }
                            ColourButton { colour: param.modelData.setting }
                        }
                    }
                }
            }
        }
    }
    Section {
        visible: page.isLab
        iconName: "crosshair"
        title: qsTr("fxlab.where")
        Radio { text: qsTr("fxlab.whole_video"); variable: root.lab.vars.whole; value: true }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Radio { text: qsTr("fxlab.only_from"); variable: root.lab.vars.whole; value: false; height: Ui.control }
            MomentField { moment: root.lab.parts.from; fieldWidth: 90 }
            Label { text: qsTr("fxlab.to"); height: Ui.control }
            MomentField { moment: root.lab.parts.to; fieldWidth: 90 }
            Label { text: qsTr("fxlab.fade_s"); height: Ui.control }
            Field { variable: root.lab.vars.fade; implicitWidth: 70; mono: true }
        }
        GridLayout {
            Layout.fillWidth: true
            columns: root.width > 860 ? 2 : 1
            columnSpacing: Ui.s5
            Slider { Layout.fillWidth: true; label: qsTr("fxlab.strength"); variable: root.lab.vars.mix; from: 0; to: 100; step: 1 }
            FormRow {
                label: qsTr("fxlab.blend"); labelWidth: 80
                Choice { variable: root.lab.vars.blend; model: root.lab.blendChoices; Layout.fillWidth: true }
            }
        }
        FormRow {
            label: qsTr("fxlab.shape"); labelWidth: 80
            Choice { variable: root.lab.vars.shape; model: root.lab.shapeChoices; Layout.fillWidth: true }
        }
        GridLayout {
            visible: root.lab.vars.shape.value !== root.lab.shapeChoices[0]
            Layout.fillWidth: true
            columns: root.width > 860 ? 3 : 2
            columnSpacing: Ui.s5
            Repeater {
                model: root.lab.shapeSliders
                delegate: Slider {
                    required property var modelData
                    Layout.fillWidth: true
                    label: modelData.label
                    variable: root.lab.vars[modelData.key]
                    from: 0; to: 100; step: 1
                }
            }
        }
    }
    OutputSection { visible: page.isLab; encoder: root.lab.parts.encoder; box: root.lab.parts.out_row }

    // one of the page's own effects: its settings and where it goes
    Section {
        visible: !page.isLab
        iconName: "sliders-horizontal"
        title: qsTr("section.options")
        EffectFields { fields: root.fx.form }
    }
    Section {
        visible: !page.isLab
        iconName: "file-output"
        title: qsTr("section.output")
        OutputRow { box: root.fx.output; label: qsTr("common.output_file") }
    }

    RenderButton {
        page: root.page
        text: page.isLab ? qsTr("fxlab.render") : root.fx.buttonText
        iconName: "wand-sparkles"
    }
    LogView { Layout.fillWidth: true; log: page.log }
}
