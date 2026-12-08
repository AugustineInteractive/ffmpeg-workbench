import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// The Video Downloader's "Sign-in & bot checks": PO tokens, and the person's
// own login from a browser or a cookies.txt (saved, used by every yt-dlp run).
ColumnLayout {
    id: root
    property var login: null
    spacing: Ui.s2

    RowLayout {
        Layout.fillWidth: true
        Check {
            text: qsTr("youtube.login.po_tokens")
            variable: root.login ? root.login.lvars.po : null
            Layout.fillWidth: true
        }
        Hint { text: root.login ? root.login.bgutilState : "" }
    }
    Hint { text: qsTr("youtube.login.po_hint"); Layout.fillWidth: true }
    Rectangle { Layout.fillWidth: true; height: 1; color: Skin.c.line }
    Heading { text: qsTr("youtube.login.title"); font.pixelSize: Ui.text }
    FormRow {
        label: qsTr("youtube.login.browser")
        labelWidth: 140
        Choice {
            variable: root.login ? root.login.lvars.browser : null
            model: root.login ? root.login.browserChoices : []
            Layout.preferredWidth: 300
        }
        Button { iconName: "search"; text: qsTr("youtube.login.find"); onClicked: root.login.findBrowsers() }
    }
    Hint {
        text: root.login ? root.login.foundText : ""
        visible: text !== ""
        Layout.leftMargin: 140 + Ui.s3
    }
    FormRow {
        label: qsTr("youtube.cookies_txt")
        labelWidth: 140
        Field { variable: root.login ? root.login.lvars.cookies : null; Layout.fillWidth: true }
        Button { iconName: "folder-open"; text: qsTr("btn.browse"); onClicked: root.login.browse() }
    }
    Hint { text: qsTr("youtube.login.hint"); Layout.fillWidth: true }
    Hint { text: qsTr("youtube.login.responsible"); Layout.fillWidth: true }
}
