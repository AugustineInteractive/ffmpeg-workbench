import QtQuick
import QtQuick.Controls.Basic as B
import WbCore

// A drop-down bound to a Var.  model: a list of strings (the Var holds the text
// shown, as the Tk pages did) or of {value, text} (the Var holds the value).
B.ComboBox {
    id: root
    property var variable: null
    readonly property bool _objects: model && model.length > 0 && typeof model[0] === "object"
    textRole: _objects ? "text" : ""
    valueRole: _objects ? "value" : ""
    implicitHeight: Ui.control
    implicitWidth: Math.max(160, Math.min(420, _widest + 56))
    property real _widest: 0
    font.pixelSize: Ui.text
    hoverEnabled: true

    function _sync() {
        if (!variable || !model) return
        var i = _objects ? indexOfValue(variable.value) : find(String(variable.value))
        if (i !== currentIndex) currentIndex = i
    }
    onActivated: function(index) {
        if (!variable) return
        variable.value = _objects ? model[index].value : model[index]
    }
    Component.onCompleted: { _sync(); _measure() }
    onModelChanged: { _sync(); _measure() }
    Connections {
        target: root.variable
        function onChanged() { root._sync() }
    }
    TextMetrics { id: tm; font: root.font }
    function _measure() {
        var w = 0
        if (!model) return
        for (var i = 0; i < model.length; ++i) {
            tm.text = _objects ? model[i].text : model[i]
            w = Math.max(w, tm.advanceWidth)
        }
        _widest = w
    }

    contentItem: Text {
        leftPadding: Ui.s3
        rightPadding: root.indicator.width + Ui.s2
        text: root.displayText
        font: root.font
        color: root.enabled ? Skin.c.fieldText : Skin.c.textDim
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
    indicator: Icon {
        x: root.mirrored ? Ui.s2 : root.width - width - Ui.s2
        y: (root.height - height) / 2
        name: "chevron-down"
        size: 16
        color: Skin.c.textDim
    }
    background: Rectangle {
        radius: Ui.radiusSmall
        color: Skin.c.field
        border.width: root.visualFocus || root.popup.visible ? 2 : 1
        border.color: root.visualFocus || root.popup.visible ? Skin.c.focus
                    : root.hovered ? Skin.c.lineStrong : Skin.c.line
        opacity: root.enabled ? 1 : 0.5
    }
    delegate: B.ItemDelegate {
        id: d
        required property var modelData
        required property int index
        width: ListView.view ? ListView.view.width : implicitWidth
        height: 32
        highlighted: root.highlightedIndex === index
        contentItem: Text {
            text: root._objects ? d.modelData.text : d.modelData
            font: root.font
            color: root.currentIndex === d.index ? Skin.c.accent : Skin.c.text
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }
        background: Rectangle {
            radius: Ui.radiusSmall - 2
            color: d.highlighted ? Skin.c.accentSoft : "transparent"
        }
    }
    popup: B.Popup {
        y: root.height + 4
        width: Math.max(root.width, Math.min(480, root._widest + 40))
        implicitHeight: Math.min(contentItem.implicitHeight + 8, 360)
        padding: 4
        contentItem: ListView {
            clip: true
            implicitHeight: contentHeight
            model: root.popup.visible ? root.delegateModel : null
            currentIndex: root.highlightedIndex
            boundsBehavior: Flickable.StopAtBounds
            B.ScrollIndicator.vertical: B.ScrollIndicator {}
        }
        background: Rectangle {
            radius: Ui.radiusSmall
            color: Skin.c.raised
            border.color: Skin.c.lineStrong
        }
        enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Ui.quick } }
    }
}
