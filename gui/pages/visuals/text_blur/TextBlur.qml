import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as B
import WbCore
import Wb
import ".."

// Text Blurrer: the text on a video found by itself, outlined on the picture;
// a click blurs one (or leaves it), boxes can be moved, resized or drawn.
PageView {
    id: root
    subtitle: qsTr("text_blur.subtitle")
    readonly property var found: page.parts.found
    readonly property var cover: page.parts.cover

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Icon {
                name: page.statusTone === "bad" ? "circle-alert" : (page.statusTone === "ok" ? "scan-text" : "loader")
                size: 16
                color: page.statusTone === "bad" ? Skin.c.bad : (page.statusTone === "ok" ? Skin.c.accent : Skin.c.textDim)
            }
            Label {
                text: page.status
                Layout.fillWidth: true
                color: page.statusTone === "bad" ? Skin.c.bad : (page.statusTone === "ok" ? Skin.c.text : Skin.c.textDim)
                font.pixelSize: Ui.textSmall
            }
        }
    }

    GridLayout {
        Layout.fillWidth: true
        columns: width > 860 ? 2 : 1
        columnSpacing: Ui.s4
        rowSpacing: Ui.s4

        Section {
            Layout.alignment: Qt.AlignTop
            Layout.fillWidth: true
            Layout.preferredWidth: 300
            Layout.horizontalStretchFactor: 3
            BoxPreview { preview: page.parts.preview; editor: page.parts.picker; scrub: page.parts.scrub }
            Hint { text: qsTr("text_blur.click_hint"); Layout.fillWidth: true }
        }

        Section {
            Layout.alignment: Qt.AlignTop
            Layout.fillWidth: true
            Layout.preferredWidth: 200
            Layout.horizontalStretchFactor: 2
            iconName: "scan-text"
            title: qsTr("text_blur.found")
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 260
                radius: Ui.radiusSmall
                color: Skin.c.field
                border.color: Skin.c.line
                clip: true
                ListView {
                    id: list
                    anchors.fill: parent
                    anchors.margins: 1
                    clip: true
                    model: root.found ? root.found.rows : []
                    B.ScrollBar.vertical: B.ScrollBar {}
                    delegate: Rectangle {
                        id: row
                        required property var modelData
                        width: ListView.view.width
                        height: Math.max(32, rowText.implicitHeight + 10)
                        color: rowArea.containsMouse ? Skin.c.cardHover : "transparent"
                        MouseArea {
                            id: rowArea
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.found.show(row.modelData.index)
                        }
                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: Ui.s1
                            anchors.rightMargin: Ui.s2
                            spacing: Ui.s1
                            B.CheckBox {
                                id: tick
                                checked: row.modelData.chosen
                                onToggled: root.found.tick(row.modelData.index, checked)
                                indicator: Rectangle {
                                    implicitWidth: 18; implicitHeight: 18; radius: 5
                                    x: tick.leftPadding; y: (tick.height - height) / 2
                                    color: tick.checked ? Skin.c.accent : Skin.c.field
                                    border.color: tick.checked ? Skin.c.accent : Skin.c.lineStrong
                                    Icon { anchors.centerIn: parent; name: tick.checked ? "check" : ""; size: 13; color: Skin.c.textOnAccent }
                                }
                            }
                            Text {
                                id: rowText
                                Layout.fillWidth: true
                                text: row.modelData.text
                                wrapMode: Text.Wrap
                                color: row.modelData.sure ? Skin.c.fieldText : Skin.c.textDim
                                font.pixelSize: Ui.textSmall
                                font.weight: row.modelData.chosen ? Font.DemiBold : Font.Normal
                            }
                        }
                    }
                    Label {
                        anchors.centerIn: parent
                        visible: list.count === 0
                        width: parent.width - Ui.s4
                        horizontalAlignment: Text.AlignHCenter
                        text: page.status
                        dim: true
                        font.pixelSize: Ui.textSmall
                    }
                }
            }
            Check { text: root.found ? root.found.maybeText : ""; variable: root.found ? root.found.maybe : null }
            Flow {
                Layout.fillWidth: true
                spacing: Ui.s2
                Button { small: true; iconName: "check-check"; text: qsTr("text_blur.choose_all"); onClicked: root.found.choose_all(true) }
                Button { small: true; iconName: "x"; text: qsTr("text_blur.choose_none"); onClicked: root.found.choose_all(false) }
                Button { small: true; iconName: "refresh-cw"; text: qsTr("text_blur.find_again"); onClicked: root.found.find_again() }
            }
        }
    }

    Section {
        iconName: "eye-off"
        title: qsTr("text_blur.how_to_hide")
        Choice { variable: page.parts.kind.text; model: page.parts.kind.labels; Layout.preferredWidth: 420 }
        Hint { text: page.kindNote; visible: text !== ""; Layout.fillWidth: true }
        GridLayout {
            Layout.fillWidth: true
            columns: 3
            columnSpacing: Ui.s5
            Slider {
                Layout.fillWidth: true
                label: qsTr("text_blur.strength")
                variable: page.vars.strength_var; from: 0.2; to: 1.0; step: 0.05
                enabled: page.strengthOn
                opacity: enabled ? 1 : 0.5
            }
            Slider { Layout.fillWidth: true; label: qsTr("text_blur.margin"); variable: page.vars.margin_var; from: 0; to: 1; step: 0.05 }
            Slider { Layout.fillWidth: true; label: qsTr("text_blur.time_margin"); variable: page.parts.timing.var; from: 0; to: 2; step: 0.1; suffix: " s" }
        }
        Check { text: qsTr("text_blur.show_result"); variable: page.vars.result_var }
        Check {
            text: qsTr("text_blur.cover")
            variable: root.cover?.settings.on ?? null
            enabled: root.cover && root.cover.allowed
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.leftMargin: Ui.s5
            spacing: Ui.s2
            visible: !!root.cover?.settings.on.value
            RowLayout {
                spacing: Ui.s4
                Radio { text: qsTr("text_blur.cover_image"); variable: root.cover?.settings.kind; value: "image" }
                Radio { text: qsTr("text_blur.cover_text"); variable: root.cover?.settings.kind; value: "text" }
            }
            FileRow {
                box: root.cover?.image ?? null
                label: qsTr("text_blur.cover_file")
                visible: root.cover?.settings.kind.value === "image"
            }
            FormRow {
                label: qsTr("text_blur.cover_words")
                labelWidth: 150
                visible: root.cover?.settings.kind.value === "text"
                Field { variable: root.cover?.settings.text; Layout.fillWidth: true }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: Ui.s5
                Slider { Layout.fillWidth: true; label: qsTr("text_blur.cover_size"); variable: root.cover?.settings.fill; from: 0.3; to: 1; step: 0.05 }
                Slider { Layout.fillWidth: true; label: qsTr("text_blur.cover_opacity"); variable: root.cover?.settings.alpha; from: 0.2; to: 1; step: 0.05 }
            }
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("text_blur.blur_chosen"); iconName: "eye-off" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
