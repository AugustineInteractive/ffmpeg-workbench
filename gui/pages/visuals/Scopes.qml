import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// Video Scopes: the picture and its scope side by side, at any moment.
PageView {
    id: root
    subtitle: qsTr("scopes.subtitle")

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Repeater {
                model: page.scopeChoices
                delegate: Button {
                    required property var modelData
                    small: true
                    iconName: modelData.icon
                    text: modelData.text
                    kind: page.vars.scope_var.value === modelData.value ? "primary" : "normal"
                    onClicked: page.vars.scope_var.value = modelData.value
                }
            }
        }
        RowLayout {
            id: views
            Layout.fillWidth: true
            spacing: Ui.s2
            readonly property real viewHeight: Math.round((width - Ui.s2) / 2 * 9 / 16)
            Preview {
                preview: page.parts.picture
                controls: false
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                Layout.preferredHeight: views.viewHeight
            }
            Preview {
                preview: page.parts.scope_view
                controls: false
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                Layout.preferredHeight: views.viewHeight
                Tag {
                    anchors.left: parent.left; anchors.top: parent.top; anchors.margins: Ui.s2
                    text: {
                        for (var i = 0; i < page.scopeChoices.length; ++i)
                            if (page.scopeChoices[i].value === page.vars.scope_var.value) return page.scopeChoices[i].text
                        return ""
                    }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            B.Slider {
                id: pos
                Layout.fillWidth: true
                from: 0
                to: Math.max(0.01, page.length)
                value: Number(page.vars.pos_var.value)
                enabled: page.length > 0
                onMoved: page.vars.pos_var.value = value
                Keys.onPressed: function(e) {
                    var n = (e.modifiers & Qt.ShiftModifier) ? Math.round(page.rate) : 1
                    if (e.key === Qt.Key_Period || e.key === Qt.Key_Greater) { page.stepFrames(n); e.accepted = true }
                    else if (e.key === Qt.Key_Comma || e.key === Qt.Key_Less) { page.stepFrames(-n); e.accepted = true }
                }
                background: Rectangle {
                    x: pos.leftPadding; y: pos.topPadding + pos.availableHeight / 2 - 2
                    width: pos.availableWidth; height: 4; radius: 2; color: Skin.c.line
                    Rectangle { width: pos.visualPosition * parent.width; height: 4; radius: 2; color: Skin.c.accent }
                }
                handle: Rectangle {
                    x: pos.leftPadding + pos.visualPosition * (pos.availableWidth - width)
                    y: pos.topPadding + pos.availableHeight / 2 - 7
                    width: 14; height: 14; radius: 7; color: Skin.c.text
                    border.width: pos.visualFocus ? 2 : 0; border.color: Skin.c.focus
                }
            }
            Text {
                text: Tools.clock(Number(page.vars.pos_var.value))
                color: Skin.c.textDim
                font.family: Ui.mono
                font.pixelSize: Ui.textSmall
            }
            Button { iconName: "camera"; text: qsTr("scopes.save_snapshot"); onClicked: page.snapshot() }
        }
        Hint { text: page.helpFor(page.vars.scope_var.value); Layout.fillWidth: true }
    }

    Section {
        iconName: "scan-search"
        title: qsTr("scopes.check_section")
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s3
            Button {
                iconName: page.parts.check.busy ? "square" : "search"
                text: page.parts.check.busy ? qsTr("scopes.check_stop") : qsTr("scopes.check_button")
                onClicked: page.parts.check.toggle()
            }
            Label { text: page.parts.check.status; dim: true; Layout.fillWidth: true }
        }
        Rectangle {
            Layout.fillWidth: true
            visible: page.parts.check.rows.length > 0
            implicitHeight: Math.min(list.contentHeight, 5 * 30) + 8
            radius: Ui.radiusSmall
            color: Skin.c.console
            border.color: Skin.c.line
            ListView {
                id: list
                anchors.fill: parent
                anchors.margins: 4
                clip: true
                model: page.parts.check.rows
                B.ScrollBar.vertical: B.ScrollBar {}
                delegate: Rectangle {
                    required property var modelData
                    required property int index
                    width: ListView.view.width
                    height: 30
                    radius: 4
                    color: hover.hovered || ListView.isCurrentItem ? Skin.c.accentSoft : "transparent"
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: Ui.s2
                        spacing: Ui.s3
                        Icon {
                            name: modelData.kind === "dark" ? "moon" : modelData.kind === "blown" ? "sun" : "alert-triangle"
                            size: 14
                            color: modelData.kind === "illegal" ? Skin.c.warn : Skin.c.textDim
                        }
                        Text { text: modelData.span; color: Skin.c.consoleText; font.family: Ui.mono; font.pixelSize: Ui.textSmall; Layout.preferredWidth: 190 }
                        Text { text: modelData.issue; color: Skin.c.consoleText; font.pixelSize: Ui.textSmall; Layout.fillWidth: true }
                    }
                    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: { list.currentIndex = index; page.parts.check.pick(index) } }
                }
            }
        }
        Hint { text: qsTr("scopes.check_explained"); Layout.fillWidth: true }
    }

    Section {
        iconName: "clapperboard"
        title: qsTr("scopes.scope_video_section")
        FormRow {
            label: qsTr("scopes.layout_label"); labelWidth: 150
            Choice { variable: page.vars.layout_var; model: page.layoutChoices; Layout.fillWidth: true }
        }
        EncoderBox { encoder: page.parts.encoder; Layout.fillWidth: true }
        OutputRow { box: page.parts.out_row; label: qsTr("common.output_file") }
    }
    RenderButton { page: root.page; text: qsTr("scopes.scope_video_button"); iconName: "clapperboard" }
    LogView { Layout.fillWidth: true; log: page.log }
}
