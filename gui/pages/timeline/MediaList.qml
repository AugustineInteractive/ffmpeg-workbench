import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// The media bin (gui/pages/timeline/media_bin.py): files brought in (added,
// or dropped here), and buttons that put the chosen one on a track.
// Double-click one: onto the end of the main track.
Section {
    id: root
    function tip(name) { return page ? page.tip(name) : "" }
    property var page: null
    readonly property var bin: page ? page.parts.bin : null
    iconName: "library-big"
    title: qsTr("timeline.media")
    spacing: Ui.s2

    Rectangle {
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 120
        radius: Ui.radiusSmall
        color: drop.containsDrag ? Skin.c.accentSoft : Skin.c.field
        border.color: drop.containsDrag ? Skin.c.accent : Skin.c.line
        ListView {
            id: list
            anchors.fill: parent
            anchors.margins: 2
            clip: true
            model: root.bin ? root.bin.items : []
            currentIndex: root.bin ? root.bin.current : -1
            B.ScrollBar.vertical: B.ScrollBar {}
            delegate: Rectangle {
                required property var modelData
                required property int index
                width: ListView.view.width
                height: 30
                radius: Ui.radiusSmall - 2
                color: index === list.currentIndex ? Skin.c.accentSoft : (hover.hovered ? Skin.c.cardHover : "transparent")
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: Ui.s2
                    anchors.rightMargin: Ui.s2
                    spacing: Ui.s2
                    Icon {
                        size: 14
                        name: modelData.kind === "audio" ? "file-audio" : modelData.kind === "image" ? "file-image" : "file-video"
                        color: Skin.c.textDim
                    }
                    Text {
                        Layout.fillWidth: true
                        text: modelData.name
                        color: Skin.c.text
                        font.pixelSize: Ui.textSmall
                        elide: Text.ElideMiddle
                    }
                }
                HoverHandler { id: hover }
                B.ToolTip.visible: hover.hovered
                B.ToolTip.delay: 800
                B.ToolTip.text: modelData.path
                TapHandler {
                    onTapped: root.bin.choose(index)
                    onDoubleTapped: { root.bin.choose(index); root.bin.put("main") }
                }
            }
        }
        Hint {
            anchors.centerIn: parent
            width: parent.width - Ui.s4
            visible: list.count === 0
            horizontalAlignment: Text.AlignHCenter
            text: qsTr("files.drop_or_browse")
        }
        DropArea {
            id: drop
            anchors.fill: parent
            onDropped: function(d) { if (d.hasUrls && root.bin.drop(d.urls)) d.acceptProposedAction() }
        }
    }
    Button {
        Layout.fillWidth: true
        small: true
        iconName: "plus"
        text: qsTr("timeline.add_media").replace(/^[\s+]+/, "")
        onClicked: root.bin.browse()
    }
    Label { text: qsTr("timeline.put_on"); dim: true; font.pixelSize: Ui.textSmall }
    RowLayout {
        Layout.fillWidth: true
        spacing: Ui.s1
        Repeater {
            model: [["main", "timeline.to_main", "to_main"], ["overlay", "timeline.to_overlay", "to_overlay"], ["audio", "timeline.to_music", "to_music"]]
            delegate: Button {
                required property var modelData
                Layout.fillWidth: true
                small: true
                text: qsTr(modelData[1])
                enabled: root.bin && root.bin.current >= 0
                onClicked: root.bin.put(modelData[0])
                B.ToolTip.text: root.tip(modelData[2])
            }
        }
    }
}
