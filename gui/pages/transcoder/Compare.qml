import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import "."

// Compare & Quality: how much an encode lost - VMAF, SSIM, PSNR, the worst moments.
PageView {
    id: root
    subtitle: qsTr("compare.how_much_quality_did_an_encode_lose")
    readonly property var ab: page.parts.ab

    Section {
        FileRow { box: page.parts.ref_row; label: qsTr("compare.original") }
        FileRow { box: page.parts.dist_row; label: qsTr("compare.encoded_copy") }
        Hint { text: page.about; Layout.fillWidth: true }
        GridLayout {
            Layout.fillWidth: true
            columns: 2
            columnSpacing: Ui.s2
            Label { text: qsTr("compare.original_2"); dim: true; font.weight: Font.DemiBold }
            Label { text: qsTr("compare.encoded"); dim: true; font.weight: Font.DemiBold }
            Preview { preview: root.ab.ref; controls: false; Layout.fillWidth: true; Layout.preferredHeight: width * 9 / 16 }
            Preview { preview: root.ab.dist; controls: false; Layout.fillWidth: true; Layout.preferredHeight: width * 9 / 16 }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            B.Slider {
                id: scrub
                Layout.fillWidth: true
                from: 0
                to: Math.max(0.01, root.ab.length)
                value: root.ab.at
                onMoved: root.ab.show(value)
                background: Rectangle {
                    x: scrub.leftPadding; y: scrub.topPadding + scrub.availableHeight / 2 - 2
                    width: scrub.availableWidth; height: 4; radius: 2; color: Skin.c.line
                    Rectangle { width: scrub.visualPosition * parent.width; height: 4; radius: 2; color: Skin.c.accent }
                }
                handle: Rectangle {
                    x: scrub.leftPadding + scrub.visualPosition * (scrub.availableWidth - width)
                    y: scrub.topPadding + scrub.availableHeight / 2 - 8
                    width: 16; height: 16; radius: 8; color: Skin.c.text
                }
            }
            Text { text: root.ab.clock; color: Skin.c.textDim; font.family: Ui.mono; font.pixelSize: Ui.textSmall }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Hint { text: qsTr("compare.save_this_moment"); height: 28; verticalAlignment: Text.AlignVCenter }
            Button { small: true; text: qsTr("compare.side_by_side"); iconName: "columns-2"; onClicked: page.save_picture("side") }
            Button { small: true; text: qsTr("compare.difference"); iconName: "diff"; onClicked: page.save_picture("difference") }
        }
    }

    Section {
        iconName: "gauge"
        title: qsTr("compare.measure")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s4
            Repeater {
                model: page.metrics
                delegate: Check { required property var modelData; text: modelData.text; variable: modelData.var }
            }
        }
        FormRow {
            label: qsTr("compare.viewing")
            Choice { variable: page.vars.model_var; model: page.modelChoices; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("common.speed")
            Choice { variable: page.vars.speed_var; model: page.speedChoices; Layout.fillWidth: true }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Label { text: qsTr("compare.skip_at_the_start_original"); height: Ui.control }
            Field { variable: page.vars.skip_ref_var; implicitWidth: 70; mono: true }
            Label { text: qsTr("compare.s_encoded"); height: Ui.control }
            Field { variable: page.vars.skip_dist_var; implicitWidth: 70; mono: true }
            Label { text: qsTr("compare.s_if_one_was_trimmed"); dim: true; height: Ui.control }
        }
        RowLayout {
            spacing: Ui.s2
            Check { text: qsTr("compare.only_the_first"); variable: page.vars.limit_on }
            Field { variable: page.vars.limit_var; implicitWidth: 70; mono: true; enabled: !!page.vars.limit_on.value }
            Label { text: qsTr("compare.seconds"); dim: true }
        }
    }

    RenderButton { page: root.page; text: qsTr("compare.measure_quality"); iconName: "gauge"; showFolder: false }

    Section {
        iconName: "chart-line"
        title: qsTr("compare.results")
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s3
            visible: page.cards.length > 0
            Repeater {
                model: page.cards
                delegate: Rectangle {
                    required property var modelData
                    width: Math.max(150, cardCol.implicitWidth + Ui.s4 * 2)
                    height: cardCol.implicitHeight + Ui.s3 * 2
                    radius: Ui.radius
                    color: Skin.c.raised
                    border.color: Skin.c.line
                    ColumnLayout {
                        id: cardCol
                        anchors.centerIn: parent
                        spacing: 2
                        Text { text: modelData.name; color: Skin.c.textDim; font.pixelSize: Ui.textSmall; font.weight: Font.DemiBold }
                        Text { text: modelData.big; color: Skin.c.text; font.pixelSize: 26; font.weight: Font.Bold }
                        Text { text: modelData.small; color: Skin.c.textDim; font.pixelSize: Ui.textSmall }
                    }
                }
            }
        }
        Notice { text: page.verdict; tone: page.verdictTone }
        ScoreGraph { Layout.fillWidth: true; graph: page.graph; onPicked: function(s) { root.ab.show(s) } }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            visible: page.worst.length > 0
            Label { text: qsTr("compare.worst_moments"); height: 28 }
            Repeater {
                model: page.worst
                delegate: Button { required property var modelData; small: true; text: modelData.text; onClicked: root.ab.show(modelData.at) }
            }
        }
        Button { text: qsTr("compare.save_the_scores_csv_json"); iconName: "save"; onClicked: page.export() }
    }
    LogView { Layout.fillWidth: true; log: page.log; lines: 4 }
}
