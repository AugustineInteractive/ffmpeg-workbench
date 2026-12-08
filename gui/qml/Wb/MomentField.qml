import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore

// A moment of a video (gui.kit.time_fields.Moment): typed (12.5, 1:02.5,
// 1:02:03.25), picked by looking at the frames, or taken from the preview.
RowLayout {
    id: root
    property var moment: null
    property int fieldWidth: 110
    spacing: 2
    Field {
        variable: root.moment ? root.moment.value : null
        implicitWidth: root.fieldWidth
        mono: true
    }
    Button {
        visible: root.moment && root.moment.canPick
        kind: "ghost"; small: true; iconName: "film"
        B.ToolTip.text: qsTr("time_fields.find_the_moment_by_looking_at_the")
        onClicked: {
            var p = root.moment.startPick()
            if (p) picker.openOn(p)
        }
    }
    Button {
        visible: root.moment && root.moment.canHere
        kind: "ghost"; small: true; iconName: "crosshair"
        B.ToolTip.text: root.moment ? root.moment.hereTip : ""
        onClicked: root.moment.use_here()
    }
    FramePicker { id: picker; moment: root.moment }
}
