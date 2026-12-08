import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// Animated Titles: title cards burned onto footage, previewed on the frame shown.
PageView {
    id: root
    subtitle: qsTr("titles.subtitle")
    headerExtra: [
        Button { iconName: "dices"; text: qsTr("common.surprise_me"); onClicked: page.surprise() }
    ]

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        Preview {
            preview: page.parts.preview
            controls: false
            Layout.fillWidth: true
            Layout.preferredHeight: Math.round(width * 9 / 16)
            Layout.maximumHeight: 380
        }
        Slider {
            Layout.fillWidth: true
            variable: page.vars.pos_var
            from: 0
            to: Math.max(0.01, page.parts.preview.length)
            step: 0.01
        }
    }

    Section {
        iconName: "type"
        title: qsTr("titles.look")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s4
            FormRow {
                width: 300
                label: qsTr("hard_subber.font_label")
                labelWidth: 80
                Choice { variable: page.vars.font_var; model: page.fontChoices; Layout.fillWidth: true }
            }
            FormRow {
                width: 260
                label: qsTr("titles.text_size")
                labelWidth: 110
                Choice { variable: page.vars.size_var; model: page.sizeChoices; Layout.fillWidth: true }
            }
            FormRow {
                width: 240
                label: qsTr("titles.animation_s")
                labelWidth: 130
                Field { variable: page.vars.anim_var; implicitWidth: 70; mono: true }
            }
        }
    }

    Section {
        iconName: "layers"
        title: qsTr("titles.title_cards")
        RowLayout {
            Layout.fillWidth: true
            Item { Layout.fillWidth: true }
            Button { iconName: "list-plus"; text: qsTr("titles.from_chapters"); onClicked: page.from_chapters() }
            Button { iconName: "plus"; text: qsTr("titles.add_card_button"); onClicked: page.addCard() }
        }
        Repeater {
            model: page.cardRows
            delegate: Rectangle {
                id: card
                required property var modelData
                Layout.fillWidth: true
                implicitHeight: cardCol.implicitHeight + Ui.s3 * 2
                radius: Ui.radiusSmall
                color: Skin.c.field
                border.color: Skin.c.line
                ColumnLayout {
                    id: cardCol
                    anchors.fill: parent
                    anchors.margins: Ui.s3
                    spacing: Ui.s2
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: Ui.s2
                        Rectangle { width: 6; height: 22; radius: 3; color: card.modelData.swatchBox.value }
                        Heading { text: card.modelData.title; font.pixelSize: Ui.text }
                        Item { Layout.fillWidth: true }
                        Button {
                            kind: "ghost"; small: true; iconName: "eye"
                            B.ToolTip.text: qsTr("btn.preview")
                            onClicked: page.showCard(card.modelData)
                        }
                        Button {
                            kind: "ghost"; small: true; iconName: "x"
                            B.ToolTip.text: qsTr("btn.remove")
                            onClicked: page.removeCard(card.modelData)
                        }
                    }
                    Flow {
                        Layout.fillWidth: true
                        spacing: Ui.s2
                        Choice {
                            variable: card.modelData.styleVar
                            model: page.styleChoices
                            onActivated: page.useCard(card.modelData)
                        }
                        Label { text: qsTr("titles.start_label"); height: Ui.control }
                        MomentField { moment: card.modelData.startMoment; fieldWidth: 100 }
                        Label { text: qsTr("titles.duration_label"); height: Ui.control }
                        Field {
                            variable: card.modelData.durationVar
                            implicitWidth: 70
                            mono: true
                            onActiveFocusChanged: if (activeFocus) page.useCard(card.modelData)
                        }
                        Button {
                            kind: "ghost"; small: true; iconName: "crosshair"
                            anchors.verticalCenter: undefined
                            B.ToolTip.text: qsTr("titles.end_at_the_frame_shown_o_sets")
                            onClicked: page.endHere(card.modelData)
                        }
                        ColourButton { colour: card.modelData.swatchBox }
                    }
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 4
                        columnSpacing: Ui.s2
                        Label { text: qsTr("titles.line_1_label") }
                        Field {
                            Layout.fillWidth: true
                            variable: card.modelData.line1Var
                            onActiveFocusChanged: if (activeFocus) page.useCard(card.modelData)
                        }
                        Label { text: qsTr("titles.line_2_label") }
                        Field {
                            Layout.fillWidth: true
                            variable: card.modelData.line2Var
                            onActiveFocusChanged: if (activeFocus) page.useCard(card.modelData)
                        }
                    }
                }
            }
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("titles.render_button"); iconName: "clapperboard" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
