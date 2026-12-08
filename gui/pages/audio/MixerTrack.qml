import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// One track of the Audio Mixer: its file and type, its fader and pan, when it
// starts and how it fades, loop and mute.
Rectangle {
    id: root
    property var track: null
    property var types: []
    readonly property var v: track ? track.vars : null
    readonly property bool on: v ? !!v.enabled.value && !v.mute.value : false
    Layout.fillWidth: true
    implicitHeight: col.implicitHeight + Ui.s3 * 2
    radius: Ui.radiusSmall
    color: Skin.c.raised
    border.color: drop.containsDrag ? Skin.c.focus : Skin.c.line
    border.width: drop.containsDrag ? 2 : 1

    DropArea {
        id: drop
        anchors.fill: parent
        onDropped: function(e) {
            if (e.hasUrls && root.track && root.track.dropUrls(e.urls)) e.acceptProposedAction()
        }
    }

    ColumnLayout {
        id: col
        anchors.fill: parent
        anchors.margins: Ui.s3
        spacing: Ui.s2
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Check { variable: root.v ? root.v.enabled : null; Accessible.name: qsTr("mixer.track_col") + " " + (root.track ? root.track.number : "") }
            Text {
                text: "T" + (root.track ? root.track.number : "")
                color: root.on ? Skin.c.accent : Skin.c.textDim
                font.pixelSize: Ui.textLarge
                font.weight: Font.Bold
                Layout.preferredWidth: 30
            }
            Field {
                Layout.fillWidth: true
                variable: root.v ? root.v.path : null
                placeholderText: qsTr("files.drop_or_browse")
                font.pixelSize: Ui.textSmall
            }
            Button { iconName: "folder-open"; onClicked: root.track.browse(); B.ToolTip.text: qsTr("btn.browse") }
            Choice { variable: root.v ? root.v.type : null; model: root.types; implicitWidth: 200; Layout.maximumWidth: Math.max(140, root.width * 0.3) }
        }
        GridLayout {
            Layout.fillWidth: true
            columns: root.width > 720 ? 4 : 2
            columnSpacing: Ui.s4
            rowSpacing: Ui.s2
            opacity: root.on ? 1 : 0.5
            Slider {
                Layout.fillWidth: true
                Layout.minimumWidth: 140
                label: qsTr("mixer.volume_label")
                variable: root.v ? root.v.volume : null
                from: 0; to: 2; step: 0.05
            }
            Slider {
                id: pan
                Layout.preferredWidth: 150
                label: qsTr("mixer.pan_col")
                variable: root.v ? root.v.pan : null
                from: -1; to: 1; step: 0.05
            }
            GridLayout {
                columns: 3
                rowSpacing: 2
                columnSpacing: Ui.s2
                Hint { text: qsTr("mixer.start_col") }
                Hint { text: qsTr("mixer.fade_up_col") }
                Hint { text: qsTr("mixer.fade_down_col") }
                Field { variable: root.v ? root.v.offset : null; implicitWidth: 72; mono: true }
                Field { variable: root.v ? root.v.fadeIn : null; implicitWidth: 56; mono: true }
                Field { variable: root.v ? root.v.fadeOut : null; implicitWidth: 56; mono: true }
            }
            ColumnLayout {
                spacing: 0
                Check { text: qsTr("mixer.loop_col"); variable: root.v ? root.v.loop : null }
                Check { text: qsTr("mixer.mute"); variable: root.v ? root.v.mute : null }
            }
        }
    }
}
