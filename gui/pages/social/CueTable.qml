import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// The Subtitle Editor's lines: #, start, end, words (a line overlapping another
// one is marked).  Click chooses, Ctrl+click adds, Shift+click chooses a run;
// Up / Down move, Delete removes, Enter goes to the words, double-click too.
Rectangle {
    id: root
    property var lines: null        // the page's CueList
    signal editWords()
    signal deleteChosen()
    radius: Ui.radiusSmall
    color: Skin.c.field
    border.color: view.activeFocus ? Skin.c.focus : Skin.c.line
    implicitWidth: 480
    implicitHeight: 360
    clip: true

    readonly property int numberWidth: 46
    readonly property int timeWidth: 104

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
                anchors.leftMargin: Ui.s2
                anchors.rightMargin: Ui.s2
                spacing: Ui.s2
                Label { text: qsTr("subtitle_editor.col_number"); font.weight: Font.DemiBold; Layout.minimumWidth: root.numberWidth; Layout.maximumWidth: root.numberWidth; horizontalAlignment: Text.AlignRight }
                Label { text: qsTr("subtitle_editor.col_start"); font.weight: Font.DemiBold; Layout.minimumWidth: root.timeWidth; Layout.maximumWidth: root.timeWidth; horizontalAlignment: Text.AlignHCenter }
                Label { text: qsTr("subtitle_editor.col_end"); font.weight: Font.DemiBold; Layout.minimumWidth: root.timeWidth; Layout.maximumWidth: root.timeWidth; horizontalAlignment: Text.AlignHCenter }
                Label { text: qsTr("subtitle_editor.col_text"); font.weight: Font.DemiBold; Layout.fillWidth: true; Layout.preferredWidth: 10 }
            }
        }
        ListView {
            id: view
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: root.lines
            boundsBehavior: Flickable.StopAtBounds
            focus: true
            activeFocusOnTab: true
            B.ScrollBar.vertical: B.ScrollBar {}
            Keys.onUpPressed: { root.lines.step(-1); positionViewAtIndex(root.lines.first(), ListView.Contain) }
            Keys.onDownPressed: { root.lines.step(1); positionViewAtIndex(root.lines.first(), ListView.Contain) }
            Keys.onDeletePressed: root.deleteChosen()
            Keys.onReturnPressed: root.editWords()
            Connections {
                target: root.lines
                function onSelectionChanged() {
                    var i = root.lines.first()
                    if (i >= 0) view.positionViewAtIndex(i, ListView.Contain)
                }
            }
            delegate: Rectangle {
                id: row
                required property int index
                required property int number
                required property string start
                required property string end
                required property string words
                required property bool overlap
                required property bool chosen
                width: ListView.view.width
                height: 30
                color: chosen ? Skin.c.accentSoft : (hover.hovered ? Skin.c.cardHover : "transparent")
                HoverHandler { id: hover }
                TapHandler {
                    acceptedModifiers: Qt.KeyboardModifierMask
                    onTapped: function(point) {
                        var m = point.modifiers
                        root.lines.click(row.index, (m & Qt.ControlModifier) !== 0, (m & Qt.ShiftModifier) !== 0)
                        view.forceActiveFocus()
                    }
                    onDoubleTapped: root.editWords()
                }
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: Ui.s2
                    anchors.rightMargin: Ui.s2
                    spacing: Ui.s2
                    RowLayout {
                        Layout.minimumWidth: root.numberWidth
                        Layout.maximumWidth: root.numberWidth
                        spacing: 2
                        Item { Layout.fillWidth: true }
                        Icon { visible: row.overlap; name: "alert-triangle"; size: 12; color: Skin.c.warn }
                        Text {
                            text: row.number
                            color: row.overlap ? Skin.c.warn : Skin.c.textDim
                            font.pixelSize: Ui.textSmall
                            font.family: Ui.mono
                        }
                    }
                    Text {
                        text: row.start
                        color: row.overlap ? Skin.c.warn : Skin.c.accent
                        font.pixelSize: Ui.textSmall
                        font.family: Ui.mono
                        horizontalAlignment: Text.AlignHCenter
                        Layout.minimumWidth: root.timeWidth
                        Layout.maximumWidth: root.timeWidth
                    }
                    Text {
                        text: row.end
                        color: row.overlap ? Skin.c.warn : Skin.c.text
                        font.pixelSize: Ui.textSmall
                        font.family: Ui.mono
                        horizontalAlignment: Text.AlignHCenter
                        Layout.minimumWidth: root.timeWidth
                        Layout.maximumWidth: root.timeWidth
                    }
                    Text {
                        text: row.words
                        color: Skin.c.fieldText
                        font.pixelSize: Ui.text
                        elide: Text.ElideRight
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        Layout.preferredWidth: 10
                    }
                }
            }
        }
    }
}
