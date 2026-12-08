import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Before any tool is open.
Item {
    ColumnLayout {
        anchors.centerIn: parent
        spacing: Ui.s3
        Icon { Layout.alignment: Qt.AlignHCenter; name: "clapperboard"; size: 56; color: Skin.c.accent }
        Heading { Layout.alignment: Qt.AlignHCenter; text: "FFmpeg Workbench"; font.pixelSize: Ui.title }
        Hint { Layout.alignment: Qt.AlignHCenter; text: qsTr("start.tip_drop_files_anywhere_in_the_app") }
    }
}
