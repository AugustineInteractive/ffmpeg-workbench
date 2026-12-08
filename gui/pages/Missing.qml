import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// A tool whose page couldn't be made (with why), or isn't made yet.
PageView {
    id: root
    Section {
        iconName: page && page.error ? "bug" : "hammer"
        title: page && page.error ? qsTr("app.page_broken") : qsTr("app.page_coming")
        Label {
            Layout.fillWidth: true
            text: page && page.error ? page.error : qsTr("app.page_coming_hint")
            font.family: page && page.error ? Ui.mono : font.family
            dim: true
        }
    }
}
