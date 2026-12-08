import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as B
import WbCore
import Wb
import ".."

// Privacy Blur: regions drawn on the video (dragged, resized, followed), each
// blurred, pixelated or boxed for as long as it's wanted.
PageView {
    id: root
    subtitle: qsTr("region_blur.hide_faces_plates_names_or_screens")
    readonly property bool hasOne: page.chosen >= 0

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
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
            BoxPreview {
                preview: page.parts.preview
                editor: page.parts.editor
                scrub: page.parts.scrub
                onDeletePressed: page.remove()
            }
            Hint { text: qsTr("region_blur.drag_on_the_picture_to_add_a"); Layout.fillWidth: true }
            Check { text: qsTr("region_blur.show_the_result_in_the_preview"); variable: page.vars.result_var }
        }

        Section {
            Layout.alignment: Qt.AlignTop
            Layout.fillWidth: true
            Layout.preferredWidth: 200
            Layout.horizontalStretchFactor: 2
            iconName: "list"
            title: qsTr("region_blur.regions")
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 7 * 30 + 2
                radius: Ui.radiusSmall
                color: Skin.c.field
                border.color: Skin.c.line
                clip: true
                ListView {
                    id: list
                    anchors.fill: parent
                    anchors.margins: 1
                    clip: true
                    model: page.rows
                    currentIndex: page.chosen
                    B.ScrollBar.vertical: B.ScrollBar {}
                    delegate: Rectangle {
                        required property string modelData
                        required property int index
                        width: ListView.view.width
                        height: 30
                        color: index === list.currentIndex ? Skin.c.accentSoft : (rowArea.containsMouse ? Skin.c.cardHover : "transparent")
                        Text {
                            anchors.fill: parent
                            anchors.leftMargin: Ui.s2
                            anchors.rightMargin: Ui.s2
                            text: parent.modelData
                            color: Skin.c.fieldText
                            font.family: Ui.mono
                            font.pixelSize: Ui.textSmall
                            verticalAlignment: Text.AlignVCenter
                            elide: Text.ElideRight
                        }
                        MouseArea { id: rowArea; anchors.fill: parent; hoverEnabled: true; onClicked: page.choose(parent.index) }
                    }
                    Label {
                        anchors.centerIn: parent
                        visible: list.count === 0
                        text: qsTr("region_blur.drag_on_the_picture_to_add_a")
                        dim: true
                        width: parent.width - Ui.s4
                        horizontalAlignment: Text.AlignHCenter
                        font.pixelSize: Ui.textSmall
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: Ui.s2
                Choice { variable: page.vars.preset_var; model: page.lists.presets; Layout.fillWidth: true }
                Button { small: true; iconName: "trash-2"; text: qsTr("btn.remove"); enabled: root.hasOne; onClicked: page.remove() }
            }
        }
    }

    Section {
        iconName: "square-dashed"
        title: qsTr("region_blur.selected_region")
        hint: root.hasOne ? "" : qsTr("region_blur.drag_on_the_picture_to_add_a")
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s5
            Choice { variable: page.vars.kind_var; model: page.lists.kinds }
            Slider { Layout.fillWidth: true; label: qsTr("region_blur.strength_col"); variable: page.vars.strength_var; from: 0.1; to: 1.0; step: 0.05 }
        }
        FormRow {
            label: qsTr("region_blur.shape")
            labelWidth: 120
            Choice { variable: page.parts.shape_box.text; model: page.parts.shape_box.labels }
            Item { Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("muter.from")
            labelWidth: 120
            SpanFields { span: page.parts.window; Layout.fillWidth: true }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            enabled: root.hasOne
            Button { small: true; iconName: "check"; text: qsTr("region_blur.apply_to_region"); onClicked: page.apply_edit() }
            Button { small: true; iconName: "arrow-right-to-line"; text: qsTr("region_blur.from_here"); onClicked: page.mark_in() }
            Button { small: true; iconName: "arrow-left-to-line"; text: qsTr("region_blur.to_here"); onClicked: page.mark_out() }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button {
                small: true
                readonly property var job: page.parts.follow_job
                readonly property bool busy: job ? job.busy : false
                iconName: busy ? "square" : "crosshair"
                kind: busy ? "normal" : "primary"
                text: !busy ? qsTr("region_blur.follow")
                    : job.fraction >= 0 ? qsTr("btn.cancel") + "  " + Math.round(job.fraction * 100) + "%"
                    : qsTr("btn.cancel")
                onClicked: busy ? job.cancel() : page.follow()
            }
            Button { small: true; iconName: "pin"; text: qsTr("region_blur.unfollow"); enabled: page.tracked; onClicked: page.unfollow() }
        }
    }

    OutputSection { encoder: page.parts.encoder; box: page.parts.out_row }
    RenderButton { page: root.page; text: qsTr("region_blur.apply_blur"); iconName: "eye-off" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
