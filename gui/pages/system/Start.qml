import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import QtQuick.Shapes
import WbCore
import Wb

// Start: "What do you want to do?" - search, a file to get suggestions for, the
// tools and files used lately, and goals that lead to the tools for them.
B.ScrollView {
    id: root
    property var page: null
    readonly property var shown: page ? page.shown : ({})
    readonly property var file: page ? page.fileShown : ({})
    readonly property bool hasFile: !!file.name
    readonly property bool wide: availableWidth > 760
    readonly property int goalColumns: Math.max(1, Math.min(4, Math.floor((column.width + Ui.s3) / 250)))
    contentWidth: availableWidth
    clip: true
    B.ScrollBar.horizontal.policy: B.ScrollBar.AlwaysOff

    Item {
        width: root.availableWidth
        implicitHeight: column.implicitHeight + Ui.s6 * 2
        ColumnLayout {
            id: column
            width: Math.min(1080, root.availableWidth - (root.wide ? Ui.s6 : Ui.s4) * 2)
            x: (parent.width - width) / 2
            y: Ui.s6
            spacing: Ui.s5

            // ── what it is ────────────────────────────────────────────────
            ColumnLayout {
                Layout.fillWidth: true
                spacing: Ui.s2
                RowLayout {
                    spacing: Ui.s2
                    Icon { name: "rocket"; size: 16; color: Skin.c.accent }
                    Text {
                        text: Tools.title("start").toUpperCase()
                        color: Skin.c.accent
                        font.pixelSize: Ui.textSmall
                        font.weight: Font.Bold
                        font.letterSpacing: 1.2
                    }
                }
                Text {
                    text: qsTr("start.what_do_you_want_to_do")
                    color: Skin.c.text
                    font.pixelSize: 32
                    font.weight: Font.Bold
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                Label {
                    text: qsTr("start.choose_a_goal_search_or_drop_in")
                    dim: true
                    font.pixelSize: Ui.textLarge
                    Layout.fillWidth: true
                }
            }

            // ── search ────────────────────────────────────────────────────
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 54
                radius: Ui.radiusLarge
                color: Skin.c.field
                border.width: search.activeFocus ? 2 : 1
                border.color: search.activeFocus ? Skin.c.focus : Skin.c.lineStrong
                Behavior on border.color { ColorAnimation { duration: Ui.quick } }
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: Ui.s4
                    anchors.rightMargin: Ui.s2
                    spacing: Ui.s3
                    Icon { name: "search"; size: 20; color: search.activeFocus ? Skin.c.accent : Skin.c.textDim }
                    TextInput {
                        id: search
                        property int _was: 0
                        readonly property var v: root.page ? root.page.vars._search_var : null
                        Layout.fillWidth: true
                        horizontalAlignment: TextInput.AlignLeft   // mirrored right to left
                        text: v && v.value !== root.page.placeholder ? v.value : ""
                        color: Skin.c.fieldText
                        font.pixelSize: Ui.textLarge
                        selectByMouse: true
                        selectionColor: Skin.c.accent
                        selectedTextColor: Skin.c.textOnAccent
                        clip: true
                        onTextEdited: {
                            var pasted = text.length - _was > 3
                            _was = text.length
                            v.value = text
                            if (pasted) root.page.takeLinkIfAny()
                        }
                        Keys.onReturnPressed: root.page.searchEnter()
                        Keys.onEnterPressed: root.page.searchEnter()
                        Keys.onEscapePressed: { root.page.clearSearch(); _was = 0 }
                        Text {
                            anchors.fill: parent
                            verticalAlignment: Text.AlignVCenter
                            horizontalAlignment: Text.AlignLeft
                            text: qsTr("start.search_placeholder")
                            color: Skin.c.textDim
                            font: search.font
                            elide: Text.ElideRight
                            visible: search.text === ""
                        }
                    }
                    Button {
                        kind: "ghost"
                        small: true
                        iconName: "x"
                        visible: search.text !== ""
                        onClicked: { root.page.clearSearch(); search._was = 0 }
                        B.ToolTip.text: qsTr("btn.clear")
                    }
                }
            }

            // ── a file, and what was used lately ──────────────────────────
            GridLayout {
                Layout.fillWidth: true
                columns: root.wide ? 2 : 1
                columnSpacing: Ui.s5
                rowSpacing: Ui.s4

                Rectangle {
                    id: zone
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignTop
                    implicitHeight: 136
                    radius: Ui.radiusLarge
                    color: drop.containsDrag ? Skin.c.accentSoft
                         : root.hasFile ? Skin.c.card
                         : zoneArea.containsMouse ? Skin.c.cardHover : "transparent"
                    border.width: root.hasFile ? 1 : 0
                    border.color: Skin.c.accent
                    Behavior on color { ColorAnimation { duration: Ui.quick } }
                    Shape {  // the dashed edge of the place to drop a file
                        anchors.fill: parent
                        visible: !root.hasFile
                        preferredRendererType: Shape.CurveRenderer
                        ShapePath {
                            strokeColor: drop.containsDrag || zoneArea.containsMouse ? Skin.c.accent : Skin.c.lineStrong
                            strokeWidth: 2
                            strokeStyle: ShapePath.DashLine
                            dashPattern: [5, 4]
                            fillColor: "transparent"
                            PathRectangle { x: 1; y: 1; width: zone.width - 2; height: zone.height - 2; radius: Ui.radiusLarge }
                        }
                    }
                    ColumnLayout {  // nothing chosen: where to drop one
                        anchors.centerIn: parent
                        width: parent.width - Ui.s6
                        visible: !root.hasFile
                        spacing: Ui.s2
                        Icon { Layout.alignment: Qt.AlignHCenter; name: "upload"; size: 28; color: drop.containsDrag ? Skin.c.accent : Skin.c.textDim }
                        Text {
                            Layout.fillWidth: true
                            horizontalAlignment: Text.AlignHCenter
                            text: qsTr("start.drop_a_video_audio_file_or_photo")
                            color: Skin.c.text
                            font.pixelSize: Ui.textLarge
                            font.weight: Font.DemiBold
                            wrapMode: Text.Wrap
                        }
                        Hint {
                            Layout.fillWidth: true
                            horizontalAlignment: Text.AlignHCenter
                            text: root.page && root.page.fileError !== "" ? root.page.fileError : qsTr("start.or_click_to_choose")
                            color: root.page && root.page.fileError !== "" ? Skin.c.bad : Skin.c.textDim
                            font.pixelSize: Ui.text
                        }
                    }
                    RowLayout {  // a file chosen: what it is
                        anchors.fill: parent
                        anchors.margins: Ui.s4
                        visible: root.hasFile
                        spacing: Ui.s4
                        Rectangle {
                            width: 56; height: 56; radius: 14
                            color: Skin.c.accentSoft
                            Icon { anchors.centerIn: parent; name: root.file.icon || "file"; size: 28; color: Skin.c.accent }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Text {
                                text: root.file.name || ""
                                color: Skin.c.text
                                font.pixelSize: Ui.textLarge
                                font.weight: Font.Bold
                                elide: Text.ElideMiddle
                                Layout.fillWidth: true
                            }
                            Label { text: root.file.about || ""; dim: true; Layout.fillWidth: true }
                            Hint { text: qsTr("start.click_to_choose_another_file") }
                        }
                        Button {
                            Layout.alignment: Qt.AlignTop
                            kind: "ghost"
                            small: true
                            iconName: "x"
                            onClicked: root.page.clearFile()
                            B.ToolTip.text: qsTr("btn.clear")
                            z: 2
                        }
                    }
                    MouseArea {
                        id: zoneArea
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.page.chooseFile()
                    }
                    DropArea {
                        id: drop
                        anchors.fill: parent
                        onDropped: function(e) { if (e.hasUrls && App.dropFiles(e.urls)) e.acceptProposedAction() }
                    }
                }

                RecentList {
                    Layout.preferredWidth: root.wide ? 290 : -1
                    Layout.fillWidth: !root.wide
                    Layout.alignment: Qt.AlignTop
                    page: root.page
                }
            }

            // ── suggestions for the file ──────────────────────────────────
            ColumnLayout {
                Layout.fillWidth: true
                visible: root.hasFile && root.page.suggested.length > 0
                spacing: Ui.s3
                SectionTitle {
                    icon: "lightbulb"
                    text: Ui.fmt(qsTr("start.suggestions_for"), { name: root.file.name || "" })
                }
                GridLayout {
                    Layout.fillWidth: true
                    columns: root.wide ? 2 : 1
                    columnSpacing: Ui.s3
                    rowSpacing: Ui.s3
                    Repeater {
                        model: root.page ? root.page.suggested : []
                        delegate: ToolCard {
                            required property var modelData
                            Layout.fillWidth: true
                            tool: modelData
                            onActivated: root.page.openTool(modelData.name)
                        }
                    }
                }
            }

            // ── goals, a goal's tools, or what the search found ───────────
            ColumnLayout {
                Layout.fillWidth: true
                spacing: Ui.s3
                LinkText {
                    visible: root.shown.mode === "goal"
                    text: qsTr("start.all_goals")
                    onActivated: root.page.showGoal("")
                }
                SectionTitle {
                    icon: root.shown.mode === "goal" ? root.shown.icon : root.shown.mode === "search" ? "search" : "compass"
                    text: root.shown.heading || ""
                }
                Hint {
                    text: root.shown.sub || ""
                    visible: text !== ""
                    font.pixelSize: Ui.text
                    Layout.fillWidth: true
                }
                Hint {
                    visible: root.shown.mode === "search" && root.shown.tools.length === 0
                    text: qsTr("start.try_other_words_or_pick_a_goal")
                    font.pixelSize: Ui.text
                    Layout.fillWidth: true
                }
                GridLayout {
                    Layout.fillWidth: true
                    visible: root.shown.mode === "goals" || (root.shown.mode === "search" && root.shown.tools.length === 0)
                    columns: root.goalColumns
                    columnSpacing: Ui.s3
                    rowSpacing: Ui.s3
                    Repeater {
                        model: root.page ? root.page.goals : []
                        delegate: GoalCard {
                            required property var modelData
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            Layout.preferredWidth: 1
                            goal: modelData
                            onActivated: root.page.showGoal(modelData.key)
                        }
                    }
                }
                GridLayout {
                    Layout.fillWidth: true
                    visible: root.shown.mode !== "goals"
                    columns: root.wide ? 2 : 1
                    columnSpacing: Ui.s3
                    rowSpacing: Ui.s3
                    Repeater {
                        model: root.shown.tools || []
                        delegate: ToolCard {
                            required property var modelData
                            Layout.fillWidth: true
                            Layout.preferredWidth: 1
                            tool: modelData
                            onActivated: root.page.openTool(modelData.name)
                        }
                    }
                }
            }

            // ── every tool, and a tip ─────────────────────────────────────
            Rectangle { Layout.fillWidth: true; height: 1; color: Skin.c.line }
            RowLayout {
                Layout.fillWidth: true
                spacing: Ui.s4
                Icon { name: "house"; size: 16; color: Skin.c.accent }
                LinkText {
                    text: qsTr("start.browse_all_tools_on_home")
                    onActivated: root.page.goHome()
                }
                Item { Layout.fillWidth: true }
                Hint {
                    text: qsTr("start.tip_drop_files_anywhere_in_the_app")
                    horizontalAlignment: Text.AlignRight
                    Layout.maximumWidth: column.width * 0.5
                }
            }
        }
    }
}
