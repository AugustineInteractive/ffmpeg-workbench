import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Settings > Developer: run a command (FFmpeg's, usually) and see what it says.
ColumnLayout {
    id: root
    property var page: null
    readonly property var part: page ? page.parts.dev : null
    spacing: Ui.s4

    Section {
        iconName: "square-terminal"
        title: qsTr("advanced_settings.ffmpeg_command_runner")
        hint: qsTr("advanced_settings.run_any_custom_ffmpeg_command")
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s2
            Field {
                variable: root.part.vars.dev_cmd_var
                mono: true
                Layout.fillWidth: true
                onAccepted: root.part.run()
            }
            Button { kind: "primary"; iconName: "play"; text: qsTr("advanced_settings.run"); onClicked: root.part.run() }
        }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { small: true; text: qsTr("advanced_settings.paste_version"); onClicked: root.part.paste("version") }
            Button { small: true; text: qsTr("advanced_settings.paste_codecs"); onClicked: root.part.paste("codecs") }
            Button { small: true; kind: "ghost"; iconName: "eraser"; text: qsTr("advanced_settings.clear"); onClicked: root.part.clear() }
        }
        Label { text: qsTr("encode_queue.output_label"); dim: true }
        LogView { Layout.fillWidth: true; log: root.part.console; lines: 18 }
    }
}
