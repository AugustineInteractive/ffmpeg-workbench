import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// A tinted line of news on a transcoder page: a plan, a finding, a warning.
//   Notice { text: page.planText; tone: page.planWarn ? "warn" : "" }
Rectangle {
    id: root
    property alias text: label.text
    property string tone: ""            // "", "ok", "warn", "bad"
    property string iconName: tone === "warn" || tone === "bad" ? "triangle-alert"
                            : tone === "ok" ? "circle-check" : "info"
    property bool mono: false
    Layout.fillWidth: true
    visible: label.text !== ""
    implicitHeight: label.implicitHeight + Ui.s3 * 2
    radius: Ui.radiusSmall
    color: tone === "warn" ? Skin.c.warnSoft : tone === "bad" ? Skin.c.badSoft
         : tone === "ok" ? Skin.c.okSoft : Skin.c.accentSoft
    RowLayout {
        anchors.fill: parent
        anchors.margins: Ui.s3
        spacing: Ui.s2
        Icon {
            name: root.iconName
            size: 16
            color: root.tone === "warn" ? Skin.c.warn : root.tone === "bad" ? Skin.c.bad
                 : root.tone === "ok" ? Skin.c.ok : Skin.c.accent
            Layout.alignment: Qt.AlignTop
        }
        Label {
            id: label
            Layout.fillWidth: true
            font.family: root.mono ? Ui.mono : font.family
        }
    }
}
