import QtQuick
import QtQuick.Layouts
import WbCore

// Part of a video: "[from] to [to]  (hint)" (gui.kit.time_fields.Span).
RowLayout {
    id: root
    property var span: null
    spacing: Ui.s2
    MomentField { moment: root.span ? root.span.first : null }
    Label { text: root.span ? root.span.joiner : ""; dim: true }
    MomentField { moment: root.span ? root.span.last : null }
    Hint { text: root.span ? root.span.hint : ""; visible: text !== ""; Layout.fillWidth: true }
}
