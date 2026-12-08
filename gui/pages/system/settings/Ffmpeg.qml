import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Settings > FFmpeg: the FFmpeg in use, and your own instead.
ColumnLayout {
    id: root
    property var page: null
    readonly property var part: page ? page.parts.tools : null
    spacing: Ui.s4

    Section {
        iconName: "cpu"
        title: qsTr("advanced_settings.version_status_section")
        hint: qsTr("adv.ffmpeg_management")
        RowLayout {
            spacing: Ui.s3
            Rectangle {
                width: 40; height: 40; radius: 10
                color: Skin.c.accentSoft
                Icon { anchors.centerIn: parent; name: "film"; size: 20; color: Skin.c.accent }
            }
            ColumnLayout {
                spacing: 2
                Layout.fillWidth: true
                Label { text: root.part.local; font.family: Ui.mono; font.weight: Font.DemiBold; Layout.fillWidth: true }
                Hint { text: root.part.where; Layout.fillWidth: true; font.pixelSize: Ui.text }
            }
        }
        Hint { text: qsTr("advanced_settings.the_app_ships_the_ffmpeg_build_every"); Layout.fillWidth: true }
        Button { iconName: "folder-open"; text: qsTr("advanced_settings.open_bin_folder"); onClicked: root.part.openBin() }
    }

    Section {
        iconName: "file-cog"
        title: qsTr("advanced_settings.custom_ffmpeg_section")
        hint: qsTr("adv.ffmpeg_path_label")
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Field { variable: root.part.vars.ffmpeg_path_var; Layout.fillWidth: true; mono: true; placeholderText: qsTr("settings.ffmpeg_bundled_placeholder") }
            Button { iconName: "folder-open"; text: qsTr("btn.browse"); onClicked: root.part.browse() }
        }
        Hint { text: qsTr("settings.ffmpeg_saved_with_defaults"); Layout.fillWidth: true }
    }
}
