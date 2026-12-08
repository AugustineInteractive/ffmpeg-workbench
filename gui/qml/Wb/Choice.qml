import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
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
    readonly property real need: Math.max(120, Math.min(560, _widest + 84))
    implicitWidth: Math.max(160, need)
    Layout.minimumWidth: need
    property real _widest: 0
    font.pixelSize: Ui.text
    hoverEnabled: true

    // the person's own order (the ⇅): the list shows it, the top one starts chosen
    property int _rev: 0
    readonly property bool _strings: model && model.length > 1 && typeof model[0] === "string"
    readonly property bool reorderable: _strings && variable !== null && App.orders.reorderable(variable)
    readonly property var shown: { _rev; return reorderable ? App.orders.arranged(variable, model) : (model || []) }
    Connections {
        target: App.orders
        function onChanged(key) { if (root.variable && root.variable.order_key === key) root._rev++ }
    }
    function _top() {
        if (!reorderable) return
        var top = App.orders.top(variable, model)
        if (top !== "" && top !== String(variable.value)) variable.value = top
    }

    function _sync() {
        if (!variable || !model) return
        var i = _objects ? indexOfValue(variable.value) : find(String(variable.value))
        if (i !== currentIndex) currentIndex = i
    }
    onActivated: function(index) {
        if (!variable) return
        variable.value = _objects ? model[index].value : model[index]
    }
    Component.onCompleted: { _top(); _sync(); _measure() }
    onModelChanged: { _sync(); _measure() }
    Connections {
        target: root.variable
        function onChanged() { root._sync() }
    }
    // measured the way the choice is drawn (TextMetrics' advance can be a few
    // percent short of a Text's width on some font engines: Windows')
    Text { id: probe; visible: false; font: root.font }
    function _measure() {
        var w = 0
        if (!model) return
        for (var i = 0; i < model.length; ++i) {
            probe.text = _objects ? model[i].text : model[i]
            w = Math.max(w, probe.implicitWidth)
        }
        probe.text = ""
        _widest = Math.ceil(w) + 2
    }

    contentItem: Text {
        leftPadding: Ui.s3
        rightPadding: root.indicator.width + Ui.s2 + (reorderButton.visible ? 26 : 0)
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
    Button {
        id: reorderButton
        visible: root.reorderable && root.enabled && (root.hovered || root.activeFocus || hovered)
        kind: "ghost"
        small: true
        iconName: "arrow-up-down"
        width: 24; height: 24
        x: root.mirrored ? 28 : root.width - width - 28
        y: (root.height - height) / 2
        focusPolicy: Qt.NoFocus
        onClicked: reorderBox.open()
        B.ToolTip.text: qsTr("reorder.tip")
    }
    ReorderBox { id: reorderBox; choice: root }
    Keys.onPressed: function(e) {
        if (root.reorderable && e.key === Qt.Key_F10 && (e.modifiers & Qt.ShiftModifier)) { reorderBox.open(); e.accepted = true }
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
            model: root.popup.visible ? root.shown : null
            boundsBehavior: Flickable.StopAtBounds
            B.ScrollIndicator.vertical: B.ScrollIndicator {}
            delegate: B.ItemDelegate {
                id: d
                required property var modelData
                readonly property string label: root._objects ? modelData.text : modelData
                readonly property bool chosen: label === root.displayText
                width: ListView.view.width
                height: 32
                hoverEnabled: true
                onClicked: {
                    var i = root._objects ? root.indexOfValue(modelData.value) : root.find(modelData)
                    root.currentIndex = i
                    root.activated(i)
                    root.popup.close()
                }
                contentItem: Text {
                    text: d.label
                    font: root.font
                    color: d.chosen ? Skin.c.accent : Skin.c.text
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                }
                background: Rectangle {
                    radius: Ui.radiusSmall - 2
                    color: d.hovered ? Skin.c.accentSoft : "transparent"
                }
            }
        }
        background: Rectangle {
            radius: Ui.radiusSmall
            color: Skin.c.raised
            border.color: Skin.c.lineStrong
        }
        enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Ui.quick } }
    }
}
