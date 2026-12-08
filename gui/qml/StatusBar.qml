import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// The strip along the bottom: what the app is doing now.
Rectangle {
    id: root
    implicitHeight: 28
    color: Skin.c.sidebar
    Rectangle { width: parent.width; height: 1; color: Skin.c.line }
    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: Ui.s4
        anchors.rightMargin: Ui.s4
        spacing: Ui.s2
        Rectangle {
            width: 7; height: 7; radius: 4
            color: App.tone === "bad" ? Skin.c.bad : App.tone === "ok" ? Skin.c.ok : Skin.c.textDim
            visible: App.status !== ""
        }
        Text {
            text: App.status === "" ? qsTr("app.status.ready") : App.status
            color: App.tone === "bad" ? Skin.c.bad : Skin.c.textDim
            font.pixelSize: Ui.textSmall
            Layout.fillWidth: true
            elide: Text.ElideRight
        }
        // yt-dlp (shown once the Video Downloader has looked for it)
        Text {
            visible: App.versions.ytdlpShown
            text: App.versions.ytdlpText
            color: App.versions.ytdlpTone === "warn" ? Skin.c.warn : App.versions.ytdlpTone === "ok" ? Skin.c.ok
                 : App.versions.ytdlpTone === "bad" ? Skin.c.bad : Skin.c.textDim
            font.pixelSize: Ui.textSmall
            MouseArea {
                anchors.fill: parent
                enabled: App.versions.ytdlpClickable
                cursorShape: Qt.PointingHandCursor
                onClicked: App.versions.updateYtdlp()
            }
        }
        Rectangle { visible: App.versions.ytdlpShown; width: 1; height: 12; color: Skin.c.line }
        Text {
            text: App.versions.ffmpegText
            color: App.versions.ffmpegTone === "bad" ? Skin.c.bad : Skin.c.textDim
            font.pixelSize: Ui.textSmall
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: App.versions.explainFfmpeg() }
        }
    }
}
