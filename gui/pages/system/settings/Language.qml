import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Settings > Language: the app's language, kept for the next start (Restart now
// starts the app again in it).
ColumnLayout {
    id: root
    property var page: null
    spacing: Ui.s4

    Section {
        iconName: "languages"
        title: qsTr("advanced_settings.language_langue_idioma")
        hint: qsTr("lang.subtitle")
        FormRow {
            label: qsTr("advanced_settings.select_language")
            labelWidth: 200
            Choice {
                variable: root.page ? root.page.vars._lang_var : null
                model: root.page ? root.page.languages : []
                Layout.preferredWidth: 320
                onActivated: function(index) { root.page.chooseLanguage(root.page.languages[index]) }
            }
        }
        RowLayout {
            visible: root.page && root.page.languageNote !== ""
            Layout.fillWidth: true
            spacing: Ui.s3
            Icon { name: "circle-check"; size: 15; color: Skin.c.ok }
            Label { text: root.page ? root.page.languageNote : ""; color: Skin.c.ok; Layout.fillWidth: true }
            Button {
                kind: "primary"
                iconName: "refresh-cw"
                text: qsTr("settings.restart_now")
                onClicked: App.restart()
            }
        }
    }
}
