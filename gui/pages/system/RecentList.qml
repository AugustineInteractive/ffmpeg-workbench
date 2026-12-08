import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// The tools and files used lately (or, for someone new, where to begin).
ColumnLayout {
    id: root
    property var page: null
    readonly property var tools: page ? page.recentTools : []
    readonly property var files: page ? page.recentFiles : []
    spacing: Ui.s1

    ColumnLayout {
        visible: root.tools.length === 0 && root.files.length === 0
        spacing: Ui.s2
        Layout.fillWidth: true
        RowLayout {
            spacing: Ui.s2
            Icon { name: "sparkles"; size: 16; color: Skin.c.accent }
            Heading { text: qsTr("start.new_here"); font.pixelSize: Ui.textLarge }
        }
        Hint { text: qsTr("start.new_here_text"); font.pixelSize: Ui.text; Layout.fillWidth: true }
    }

    Text {
        visible: root.tools.length > 0
        text: qsTr("start.recently_used")
        color: Skin.c.textDim
        font.pixelSize: Ui.textSmall
        font.weight: Font.Bold
        font.capitalization: Font.AllUppercase
        font.letterSpacing: 0.6
        Layout.bottomMargin: 2
    }
    Repeater {
        model: root.tools
        delegate: RecentRow {
            required property var modelData
            Layout.fillWidth: true
            icon: modelData.icon
            text: modelData.title
            onActivated: root.page.openKey(modelData.key)
        }
    }
    Text {
        visible: root.files.length > 0
        text: qsTr("start.recent_files")
        color: Skin.c.textDim
        font.pixelSize: Ui.textSmall
        font.weight: Font.Bold
        font.capitalization: Font.AllUppercase
        font.letterSpacing: 0.6
        Layout.topMargin: root.tools.length > 0 ? Ui.s3 : 0
        Layout.bottomMargin: 2
    }
    Repeater {
        model: root.files
        delegate: RecentRow {
            required property var modelData
            Layout.fillWidth: true
            icon: "file-video"
            text: modelData.name
            tip: modelData.path
            onActivated: root.page.openRecentFile(modelData.path)
        }
    }
}
