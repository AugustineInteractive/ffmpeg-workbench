import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// The Muter: chosen moments silenced, bleeped or turned down - or all the sound.
PageView {
    id: root
    subtitle: qsTr("muter.silence_or_bleep_moments_or_remove_the")
    readonly property var preview: page ? page.parts.preview : null
    readonly property real dur: preview ? preview.length : 0
    readonly property string mode: page ? page.vars.mode_var.value : ""
    readonly property bool needsMoments: mode === "silence" || mode === "bleep" || mode === "lower"

    Section {
        iconName: "files"
        title: qsTr("common.files")
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
    }

    Section {
        iconName: "volume-x"
        title: qsTr("muter.moments")
        GridLayout {
            id: grid
            Layout.fillWidth: true
            columns: width > 760 ? 2 : 1
            columnSpacing: Ui.s4
            rowSpacing: Ui.s3
            ColumnLayout {
                Layout.preferredWidth: 420
                Layout.maximumWidth: 420
                Layout.alignment: Qt.AlignTop
                spacing: Ui.s2
                Preview {
                    preview: root.preview
                    Layout.preferredWidth: 420
                    Layout.preferredHeight: 236
                }
                // where the moments are, and the frame shown
                Item {
                    Layout.fillWidth: true
                    implicitHeight: 26
                    Rectangle {
                        id: lane
                        anchors.left: parent.left; anchors.right: parent.right
                        anchors.leftMargin: 8; anchors.rightMargin: 8
                        anchors.verticalCenter: parent.verticalCenter
                        height: 6; radius: 3
                        color: Skin.c.line
                        Repeater {
                            model: page.spans
                            delegate: Rectangle {
                                required property var modelData
                                x: root.dur > 0 ? modelData.start / root.dur * lane.width : 0
                                width: root.dur > 0 ? Math.max(2, (modelData.end - modelData.start) / root.dur * lane.width) : 0
                                height: parent.height; radius: 3
                                color: Skin.c.bad
                            }
                        }
                    }
                    B.Slider {
                        id: pos
                        anchors.fill: parent
                        from: 0; to: Math.max(root.dur, 0.01)
                        value: Number(page.vars.pos_var.value)
                        onMoved: page.vars.pos_var.value = value
                        background: Item {}
                        handle: Rectangle {
                            x: pos.leftPadding + pos.visualPosition * (pos.availableWidth - width)
                            y: (pos.height - height) / 2
                            width: 14; height: 14; radius: 7
                            color: Skin.c.text
                            border.width: pos.visualFocus ? 3 : 0
                            border.color: Skin.c.focus
                        }
                    }
                }
            }
            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumHeight: 160
                radius: Ui.radiusSmall
                color: Skin.c.field
                border.color: Skin.c.line
                ListView {
                    id: list
                    anchors.fill: parent
                    anchors.margins: 4
                    clip: true
                    model: page.moments
                    delegate: Rectangle {
                        required property var modelData
                        required property int index
                        width: ListView.view.width
                        height: 34
                        radius: Ui.radiusSmall - 2
                        color: rowHover.hovered ? Skin.c.accentSoft : "transparent"
                        HoverHandler { id: rowHover }
                        TapHandler { onTapped: page.showAt(index) }
                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: Ui.s2
                            Label { text: modelData; font.family: Ui.mono; Layout.fillWidth: true; elide: Text.ElideRight; wrapMode: Text.NoWrap }
                            Button {
                                kind: "ghost"; small: true; iconName: "trash-2"
                                B.ToolTip.text: qsTr("muter.remove_moment")
                                onClicked: page.removeAt(index)
                            }
                        }
                    }
                    Hint {
                        anchors.centerIn: parent
                        width: parent.width - Ui.s5
                        horizontalAlignment: Text.AlignHCenter
                        visible: list.count === 0
                        text: qsTr("muter.no_moments_yet")
                    }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Label { text: qsTr("muter.from") }
            SpanFields { span: page.parts.span }
            Button { text: qsTr("muter.add"); iconName: "plus"; onClicked: page.add() }
            Item { Layout.fillWidth: true }
        }
    }

    Section {
        iconName: "sliders-horizontal"
        title: qsTr("muter.what_to_do")
        spacing: Ui.s1
        Repeater {
            model: page.modeChoices
            delegate: Radio {
                required property var modelData
                text: modelData.text
                value: modelData.value
                variable: page.vars.mode_var
            }
        }
        RowLayout {
            spacing: Ui.s2
            Layout.topMargin: Ui.s2
            enabled: root.needsMoments
            opacity: enabled ? 1 : 0.5
            Label { text: qsTr("muter.fade_s") }
            Field { variable: page.vars.fade_var; mono: true; implicitWidth: 80 }
            Item { width: Ui.s3 }
            Label { text: qsTr("muter.turn_down_to"); enabled: root.mode === "lower" }
            Field { variable: page.vars.level_var; mono: true; implicitWidth: 70; enabled: root.mode === "lower" }
        }
    }

    Section {
        iconName: "file-output"
        title: qsTr("section.output")
        OutputRow { box: page.parts.out_row }
    }
    RenderButton { page: root.page; text: qsTr("muter.apply"); iconName: "volume-x" }
    LogView { Layout.fillWidth: true; log: page.log; lines: 5 }
}
