import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Settings > Language: the app's language, switched at once.
ColumnLayout {
    id: root
    property var page: null
    spacing: Ui.s4

    Section {
        iconName: "languages"
        title: qsTr("advanced_settings.language_langue_idioma")
        hint: qsTr("settings.language_subtitle_live")
        FormRow {
            label: qsTr("advanced_settings.select_language")
            labelWidth: 200
            Choice {
                id: choice
                variable: root.page ? root.page.vars._lang_var : null
                model: root.page ? root.page.languages : []
                Layout.preferredWidth: 320
                onActivated: function(index) {
                    var code = root.page.languageCode(root.page.languages[index])
                    if (code === "" || code === Lang.code) return
                    Lang.use(code)
                    root.page.languageUsed(code)
                }
            }
        }
        RowLayout {
            visible: root.page && root.page.languageNote !== ""
            spacing: Ui.s2
            Icon { name: "circle-check"; size: 15; color: Skin.c.ok }
            Label { text: root.page ? root.page.languageNote : ""; color: Skin.c.ok; font.pixelSize: Ui.textSmall }
        }
    }
}
