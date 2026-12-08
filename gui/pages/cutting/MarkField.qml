import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// A cut's mark, to the frame (a gui.kit.time_fields.Moment): typed (applied on
// Enter or on leaving the field), a frame back or on, picked by looking at the
// frames, or set to the playhead.
//   MarkField { moment: page.parts.start_mark; onCommitted: page.applyTyped("start")
//               onNudged: (n) => page.nudge("start", n); onHere: page.mark_in() }
RowLayout {
    id: root
    property var moment: null
    property string hereTip: ""
    property int fieldWidth: 120
    signal committed()
    signal nudged(int frames)
    signal here()
    spacing: 2
    Field {
        id: field
        variable: root.moment ? root.moment.value : null
        implicitWidth: root.fieldWidth
        mono: true
        onEditingFinished: root.committed()
        Keys.onUpPressed: root.nudged(1)
        Keys.onDownPressed: root.nudged(-1)
    }
    Button {
        kind: "ghost"; small: true; iconName: "chevron-left"
        B.ToolTip.text: qsTr("cutting.frame_back")
        onClicked: root.nudged(-1)
    }
    Button {
        kind: "ghost"; small: true; iconName: "chevron-right"
        B.ToolTip.text: qsTr("cutting.frame_on")
        onClicked: root.nudged(1)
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
        kind: "ghost"; small: true; iconName: "crosshair"
        B.ToolTip.text: root.hereTip
        onClicked: root.here()
    }
    FramePicker {
        id: picker
        moment: root.moment
        onClosed: root.committed()
    }
}
