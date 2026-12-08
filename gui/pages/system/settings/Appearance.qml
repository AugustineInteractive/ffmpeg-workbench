import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Settings > Appearance: the themes as small windows in their own colours, the
// falling stars of the themes that have them, and the custom theme's colours.
ColumnLayout {
    id: root
    property var page: null
    readonly property var part: page ? page.parts.skins : null
    readonly property var custom: part ? part.customPart : null
    spacing: Ui.s4

    function showCustom() { if (Skin.name === "Custom") Skin.use("Custom") }
    Connections {
        target: root.custom
        function onColourChanged() { root.showCustom() }
    }
    Connections {
        target: root.part
        function onStarsChanged() { Skin.refreshStars() }
    }

    Section {
        iconName: "palette"
        title: qsTr("adv.skins_title")
        hint: qsTr("adv.skins_subtitle")
        GridLayout {
            id: grid
            Layout.fillWidth: true
            columns: Math.max(2, Math.min(4, Math.floor(width / 200)))
            columnSpacing: Ui.s3
            rowSpacing: Ui.s3
            Repeater {
                model: root.part ? root.part.themes : []
                delegate: ThemeCard {
                    required property var modelData
                    Layout.fillWidth: true
                    theme: modelData
                    chosen: Skin.name === modelData.name
                    onPicked: { root.part.select(modelData.name); Skin.use(modelData.name) }
                }
            }
        }
        StatusLine { part: root.part }
    }

    Section {
        iconName: "sparkles"
        title: qsTr("advanced_settings.star_speed")
        hint: qsTr("advanced_settings.mystical_includes_animated_falling_star_particle")
        visible: !!Skin.c.stars
        GridLayout {
            Layout.fillWidth: true
            columns: width > 560 ? 2 : 1
            columnSpacing: Ui.s5
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                Slider {
                    Layout.fillWidth: true
                    label: qsTr("advanced_settings.star_speed") + " · " + (root.part ? root.part.speedText : "")
                    variable: root.part ? root.part.vars._star_speed_var : null
                    from: 0.15; to: 4; step: 0.05
                }
                RowLayout {
                    Hint { text: qsTr("adv.star_slow") }
                    Item { Layout.fillWidth: true }
                    Hint { text: qsTr("adv.star_fast") }
                }
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                Slider {
                    Layout.fillWidth: true
                    label: root.part ? root.part.countText : ""
                    variable: root.part ? root.part.vars._star_count_var : null
                    from: 10; to: 120; step: 1
                }
                RowLayout {
                    Hint { text: qsTr("settings.stars_few") }
                    Item { Layout.fillWidth: true }
                    Hint { text: qsTr("adv.star_many") }
                }
            }
        }
    }

    Section {
        iconName: "paintbrush"
        title: qsTr("adv.custom_title")
        hint: qsTr("adv.custom_subtitle")
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button {
                kind: "primary"
                iconName: "wand-sparkles"
                text: qsTr("advanced_settings.apply_custom_skin")
                onClicked: { root.part.select("Custom"); Skin.use("Custom") }
            }
            Button {
                iconName: "rotate-ccw"
                text: qsTr("advanced_settings.reset_to_defaults")
                onClicked: root.custom.resetDefaults()
            }
            Item { Layout.fillWidth: true }
            Tag {
                visible: Skin.name === "Custom"
                accent: true
                text: qsTr("settings.custom_in_use")
            }
        }
        StatusLine { part: root.custom }
        Repeater {
            model: root.custom ? root.custom.sections : []
            delegate: ColumnLayout {
                id: group
                required property var modelData
                Layout.fillWidth: true
                Layout.topMargin: Ui.s2
                spacing: Ui.s2
                Text {
                    text: group.modelData.title
                    color: Skin.c.textDim
                    font.pixelSize: Ui.textSmall
                    font.weight: Font.Bold
                    font.capitalization: Font.AllUppercase
                    font.letterSpacing: 0.6
                }
                GridLayout {
                    Layout.fillWidth: true
                    columns: width > 600 ? 2 : 1
                    columnSpacing: Ui.s5
                    rowSpacing: Ui.s2
                    Repeater {
                        model: group.modelData.rows
                        delegate: RowLayout {
                            id: row
                            required property var modelData
                            Layout.fillWidth: true
                            Layout.preferredWidth: 1
                            spacing: Ui.s2
                            ColourButton { colour: row.modelData.box; showHex: false }
                            Label { text: row.modelData.label; Layout.fillWidth: true; elide: Text.ElideRight; wrapMode: Text.NoWrap }
                            Field {
                                variable: row.modelData.hex
                                mono: true
                                implicitWidth: 100
                                onEditingFinished: root.custom.typed(row.modelData.key)
                            }
                        }
                    }
                }
            }
        }
    }
}
