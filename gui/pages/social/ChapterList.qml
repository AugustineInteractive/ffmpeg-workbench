import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// The Chapter Markers' list: time and title, one row per chapter; click to
// select, double-click (or Edit) to change a row in place, Enter to keep it,
// Escape to leave it, Delete to remove it.
Rectangle {
    id: root
    property var page: null
    property int editing: -1
    implicitWidth: 420
    implicitHeight: 260
    radius: Ui.radiusSmall
    color: Skin.c.field
    border.color: Skin.c.line
    clip: true

    function editSelected() {
        if (page.selected >= 0) { editing = page.selected; view.forceActiveFocus() }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 1
        spacing: 0
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 30
            color: Skin.c.raised
            radius: Ui.radiusSmall
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: Ui.s3
                anchors.rightMargin: Ui.s3
                spacing: Ui.s3
                Label { text: qsTr("chapter_markers.timestamp_col"); font.weight: Font.DemiBold; Layout.preferredWidth: 110 }
                Label { text: qsTr("chapter_markers.title_col"); font.weight: Font.DemiBold; Layout.fillWidth: true }
            }
        }
        ListView {
            id: view
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: root.page ? root.page.chapterRows : []
            currentIndex: root.page ? root.page.selected : -1
            boundsBehavior: Flickable.StopAtBounds
            B.ScrollBar.vertical: B.ScrollBar {}
            keyNavigationEnabled: true
            Keys.onDeletePressed: if (root.editing < 0) root.page.removeSelected()
            Keys.onUpPressed: if (root.page.selected > 0) root.page.selected = root.page.selected - 1
            Keys.onDownPressed: if (root.page.selected < count - 1) root.page.selected = root.page.selected + 1
            Keys.onReturnPressed: root.editSelected()
            delegate: Rectangle {
                id: row
                required property var modelData
                required property int index
                readonly property bool selected: root.page.selected === index
                readonly property bool editing: root.editing === index
                width: ListView.view.width
                height: 34
                color: selected ? Skin.c.accentSoft : (hover.hovered ? Skin.c.cardHover : "transparent")
                HoverHandler { id: hover }
                TapHandler {
                    onTapped: { root.page.selected = row.index; view.forceActiveFocus() }
                    onDoubleTapped: { root.page.selected = row.index; root.editing = row.index }
                }
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: Ui.s3
                    anchors.rightMargin: Ui.s3
                    spacing: Ui.s3
                    Text {
                        visible: !row.editing
                        text: row.modelData.time
                        color: Skin.c.accent
                        font.family: Ui.mono
                        font.pixelSize: Ui.text
                        Layout.preferredWidth: 110
                    }
                    Label {
                        visible: !row.editing
                        text: row.modelData.title
                        elide: Text.ElideRight
                        wrapMode: Text.NoWrap
                        Layout.fillWidth: true
                    }
                    B.TextField {
                        id: timeEdit
                        visible: row.editing
                        text: row.modelData.seconds
                        Layout.preferredWidth: 110
                        implicitHeight: 28
                        font.family: Ui.mono
                        color: Skin.c.fieldText
                        background: Rectangle { color: Skin.c.window; radius: 4; border.color: Skin.c.focus }
                        onAccepted: row.keep()
                        Keys.onEscapePressed: root.editing = -1
                    }
                    B.TextField {
                        id: titleEdit
                        visible: row.editing
                        text: row.modelData.title
                        Layout.fillWidth: true
                        implicitHeight: 28
                        color: Skin.c.fieldText
                        background: Rectangle { color: Skin.c.window; radius: 4; border.color: Skin.c.focus }
                        onAccepted: row.keep()
                        Keys.onEscapePressed: root.editing = -1
                    }
                    Button {
                        visible: row.editing
                        small: true; kind: "primary"; iconName: "check"
                        Accessible.name: qsTr("btn.save")
                        onClicked: row.keep()
                    }
                }
                onEditingChanged: if (editing) { titleEdit.text = modelData.title; timeEdit.text = modelData.seconds; titleEdit.forceActiveFocus(); titleEdit.selectAll() }
                function keep() {
                    if (root.page.editChapter(index, timeEdit.text, titleEdit.text)) root.editing = -1
                }
            }
        }
    }
    Hint {
        anchors.centerIn: parent
        visible: view.count === 0
        text: qsTr("chapter_markers.0_chapters")
    }
}
