import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore

// Finding a moment by looking: the frame, a slider, a frame (Shift: a second)
// back and on with the buttons or , and . - "Use this frame" puts its time in
// the field.
B.Popup {
    id: root
    property var moment: null
    property var preview: null
    property real at: 0
    parent: B.Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(760, parent.width - 80)
    modal: true
    focus: true
    padding: Ui.s4
    function openOn(p) { preview = p; at = p.time; open(); slider.forceActiveFocus() }
    function go(t) {
        at = Math.max(0, Math.min(preview ? Math.max(0, preview.length - 1 / Math.max(1, moment.rate)) : 0, t))
        preview.show(at)
    }
    function step(frames, seconds) {
        if (seconds) go(moment.step(at, Math.round(seconds * moment.rate)))
        else go(moment.step(at, frames))
    }
    function use() { moment.usePicked(at); close() }
    B.Overlay.modal: Rectangle { color: "#99000000" }
    background: Rectangle { radius: Ui.radiusLarge; color: Skin.c.raised; border.color: Skin.c.lineStrong }
    contentItem: ColumnLayout {
        spacing: Ui.s3
        Heading { text: qsTr("time_fields.pick_a_frame") }
        Preview { Layout.fillWidth: true; Layout.preferredHeight: width * 9 / 16; preview: root.preview; controls: false }
        B.Slider {
            id: slider
            Layout.fillWidth: true
            from: 0
            to: root.preview ? Math.max(0.01, root.preview.length) : 1
            value: root.at
            onMoved: root.go(value)
            Keys.onPressed: function(e) {
                var shift = e.modifiers & Qt.ShiftModifier
                if (e.key === Qt.Key_Comma || e.key === Qt.Key_Less) { shift ? root.step(0, -1) : root.step(-1, 0); e.accepted = true }
                else if (e.key === Qt.Key_Period || e.key === Qt.Key_Greater) { shift ? root.step(0, 1) : root.step(1, 0); e.accepted = true }
                else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) { root.use(); e.accepted = true }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s1
            Button { small: true; iconName: "chevrons-left"; onClicked: root.step(0, -1) }
            Button { small: true; iconName: "chevron-left"; onClicked: root.step(-1, 0) }
            Button { small: true; iconName: "chevron-right"; onClicked: root.step(1, 0) }
            Button { small: true; iconName: "chevrons-right"; onClicked: root.step(0, 1) }
            Text {
                Layout.leftMargin: Ui.s3
                text: root.moment ? root.moment.frameLabel(root.at) : ""
                color: Skin.c.accent
                font.family: Ui.mono
                font.weight: Font.DemiBold
            }
            Item { Layout.fillWidth: true }
            Button { text: qsTr("btn.cancel"); onClicked: root.close() }
            Button { kind: "primary"; iconName: "check"; text: qsTr("preview.use_this_frame"); onClicked: root.use() }
        }
        Hint { text: qsTr("preview.keys_and_one_frame_with_shift_one") }
    }
}
