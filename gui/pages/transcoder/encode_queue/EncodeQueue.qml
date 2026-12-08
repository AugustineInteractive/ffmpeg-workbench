import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb
import ".."

// Encode Queue: every render job in one list, and encode jobs of one's own.
PageView {
    id: root
    subtitle: qsTr("encode_queue.subtitle")
    readonly property var rows: page.parts.rows
    readonly property var editor: page.parts.job_editor
    readonly property var whenDone: page.parts.when_done

    function tone(status) {
        return status === "done" ? Skin.c.ok : status === "failed" ? Skin.c.bad
             : status === "active" ? Skin.c.accent : status === "skipped" ? Skin.c.warn : Skin.c.textDim
    }

    Section {
        iconName: "list-video"
        title: qsTr("encode_queue.queue_section")
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 300
            radius: Ui.radiusSmall
            color: Skin.c.field
            border.color: Skin.c.line
            ListView {
                id: view
                anchors.fill: parent
                anchors.margins: 4
                clip: true
                spacing: 2
                model: root.rows
                boundsBehavior: Flickable.StopAtBounds
                B.ScrollBar.vertical: B.ScrollBar {}
                delegate: Rectangle {
                    id: job
                    required property string taskId
                    required property string status
                    required property string name
                    required property string output
                    required property string elapsed
                    required property string progress
                    required property real fraction
                    required property bool selected
                    width: ListView.view.width
                    height: 54
                    radius: Ui.radiusSmall - 2
                    color: selected ? Skin.c.accentSoft : (hover.hovered ? Skin.c.cardHover : Skin.c.card)
                    border.color: selected ? Skin.c.accent : "transparent"
                    HoverHandler { id: hover }
                    TapHandler { onTapped: root.rows.select(job.taskId) }
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: Ui.s3
                        anchors.rightMargin: Ui.s3
                        spacing: Ui.s3
                        Rectangle {
                            implicitWidth: Math.max(84, statusText.implicitWidth + 16)
                            implicitHeight: 22
                            radius: 11
                            color: "transparent"
                            border.color: root.tone(job.status)
                            Text {
                                id: statusText
                                anchors.centerIn: parent
                                text: job.status.toUpperCase()
                                color: root.tone(job.status)
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 3
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: Ui.s2
                                Text { text: job.name; color: Skin.c.text; font.pixelSize: Ui.text; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true }
                                Text { text: job.elapsed; color: Skin.c.textDim; font.pixelSize: Ui.textSmall; font.family: Ui.mono }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: Ui.s2
                                Progress {
                                    Layout.preferredWidth: 140
                                    value: Math.max(0, job.fraction)
                                    busy: job.status === "active" && job.fraction < 0
                                    visible: job.status === "active" || job.status === "done"
                                }
                                Text { text: job.progress; color: root.tone(job.status); font.pixelSize: Ui.textSmall; elide: Text.ElideRight; Layout.fillWidth: true }
                                Text { text: job.output; color: Skin.c.textDim; font.pixelSize: Ui.textSmall; elide: Text.ElideMiddle; Layout.maximumWidth: 220 }
                            }
                        }
                    }
                }
            }
            Column {
                anchors.centerIn: parent
                spacing: Ui.s2
                visible: view.count === 0
                Icon { anchors.horizontalCenter: parent.horizontalCenter; name: "list-video"; size: 28; color: Skin.c.textDim }
                Hint { anchors.horizontalCenter: parent.horizontalCenter; text: page.stats }
            }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { text: qsTr("encode_queue.cancel_button"); iconName: "circle-stop"; kind: "danger"; enabled: root.rows.current !== ""; onClicked: page.cancel_selected() }
            Button { text: qsTr("encode_queue.retry_button"); iconName: "rotate-cw"; onClicked: page.retry() }
            Button { text: qsTr("encode_queue.move_up_button"); iconName: "arrow-up"; enabled: root.rows.current !== ""; onClicked: page.move_up() }
            Button { text: qsTr("encode_queue.move_down_button"); iconName: "arrow-down"; enabled: root.rows.current !== ""; onClicked: page.move_down() }
            Button { text: qsTr("encode_queue.clear_finished_button"); iconName: "eraser"; onClicked: page.clear_finished() }
        }
        Hint { text: page.stats; Layout.fillWidth: true }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { text: qsTr("encode_queue.save_queue_button"); iconName: "save"; onClicked: page.save_queue() }
            Button { text: qsTr("encode_queue.load_queue_button"); iconName: "folder-open"; onClicked: page.load_queue() }
        }
        Check { text: qsTr("encode_queue.low_priority"); variable: page.vars.low_var; Layout.fillWidth: true }
        FormRow {
            label: qsTr("encode_queue.when_done_label")
            labelWidth: 220
            Choice { variable: root.whenDone.choices.text; model: root.whenDone.choices.labels; Layout.fillWidth: true }
        }
        Hint { text: root.whenDone.hint; Layout.fillWidth: true }
        Label { text: qsTr("encode_queue.task_log_section"); dim: true; font.pixelSize: Ui.textSmall; font.weight: Font.DemiBold }
        LogView { Layout.fillWidth: true; log: page.parts.task_log; lines: 7 }
    }

    Section {
        iconName: "list-plus"
        title: qsTr("encode_queue.editor_section")
        FileRow { box: root.editor.sourceBox; label: qsTr("encode_queue.source_label") }
        OutputRow { box: root.editor.outputBox; label: qsTr("encode_queue.output_label") }
        GridLayout {
            Layout.fillWidth: true
            columns: width > 640 ? 4 : 2
            columnSpacing: Ui.s3
            rowSpacing: Ui.s2
            Repeater {
                model: root.editor.fields
                delegate: RowLayout {
                    required property var modelData
                    Layout.fillWidth: true
                    Layout.columnSpan: 2
                    spacing: Ui.s2
                    Label { text: modelData.label; Layout.preferredWidth: 130 }
                    Loader {
                        Layout.fillWidth: true
                        sourceComponent: modelData.choices.length > 0 ? pick : type
                        Component { id: pick; Choice { variable: modelData.var; model: modelData.choices } }
                        Component { id: type; Field { variable: modelData.var; mono: true } }
                    }
                }
            }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { text: qsTr("encode_queue.add_to_queue_button"); iconName: "plus"; kind: "primary"; onClicked: page.add_to_queue() }
            Button { text: qsTr("encode_queue.add_folder_button"); iconName: "folder-plus"; onClicked: page.add_folder() }
        }
    }
}
