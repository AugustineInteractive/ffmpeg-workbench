import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
import WbCore
import Wb

// Special Effects' browser: every effect as a card, in sections, found by
// typing (name or what it does) or by kind.  A click shows the effect.
//   EffectBrowser { catalog: page.catalog; chosen: page.chosen; onPicked: key => page.choose(key) }
ColumnLayout {
    id: root
    property var catalog: []
    property string chosen: ""
    property string kind: ""            // "" = every kind
    property alias query: search.text
    property int viewHeight: 330
    readonly property int columns: Math.max(2, Math.min(5, Math.floor(width / 190)))
    signal picked(string key)
    spacing: Ui.s3
    Layout.fillWidth: true

    function kindOf(section) { return section.group ? section.group : section.title }
    function shows(item, section) {
        if (root.kind !== "" && root.kindOf(section) !== root.kind) return false
        var q = root.query.trim().toLowerCase()
        return q === "" || item.words.toLowerCase().indexOf(q) >= 0
    }
    readonly property var kinds: {
        var out = []
        for (var i = 0; i < catalog.length; ++i) {
            var k = kindOf(catalog[i])
            if (out.indexOf(k) < 0) out.push(k)
        }
        return out
    }
    readonly property int found: {
        var n = 0
        for (var i = 0; i < catalog.length; ++i)
            for (var j = 0; j < catalog[i].items.length; ++j)
                if (shows(catalog[i].items[j], catalog[i])) n++
        return n
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: Ui.s2
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: Ui.control
            radius: Ui.radiusSmall
            color: Skin.c.field
            border.width: search.activeFocus ? 2 : 1
            border.color: search.activeFocus ? Skin.c.focus : Skin.c.line
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: Ui.s3
                anchors.rightMargin: 4
                spacing: Ui.s2
                Icon { name: "search"; size: 16; color: Skin.c.textDim }
                TextInput {
                    id: search
                    Layout.fillWidth: true
                    color: Skin.c.fieldText
                    font.pixelSize: Ui.text
                    selectByMouse: true
                    clip: true
                    verticalAlignment: TextInput.AlignVCenter
                    Text {
                        anchors.fill: parent
                        text: qsTr("effects.find_an_effect")
                        color: Skin.c.textDim
                        font: search.font
                        verticalAlignment: Text.AlignVCenter
                        visible: search.text === "" && !search.activeFocus
                    }
                }
                Button { kind: "ghost"; small: true; iconName: "x"; visible: search.text !== ""; onClicked: search.text = "" }
            }
        }
        Label { dim: true; text: Ui.fmt(qsTr("effects.n_effects"), {n: root.found}) }
    }
    Flow {
        Layout.fillWidth: true
        spacing: Ui.s1
        Button {
            small: true
            text: qsTr("effects.every_kind")
            kind: root.kind === "" ? "primary" : "normal"
            onClicked: root.kind = ""
        }
        Repeater {
            model: root.kinds
            delegate: Button {
                required property string modelData
                small: true
                text: modelData
                kind: root.kind === modelData ? "primary" : "normal"
                onClicked: root.kind = modelData
            }
        }
    }
    Rectangle {
        Layout.fillWidth: true
        Layout.preferredHeight: root.viewHeight
        radius: Ui.radiusSmall
        color: Skin.c.window
        border.color: Skin.c.line
        clip: true
        Flickable {
            id: flick
            anchors.fill: parent
            anchors.margins: Ui.s3
            contentWidth: width
            contentHeight: sections.implicitHeight
            boundsBehavior: Flickable.StopAtBounds
            B.ScrollBar.vertical: B.ScrollBar {}
            Column {
                id: sections
                width: flick.width - Ui.s3
                spacing: Ui.s3
                Repeater {
                    model: root.catalog
                    delegate: Column {
                        id: sec
                        required property var modelData
                        readonly property int shown: {
                            var n = 0
                            for (var j = 0; j < modelData.items.length; ++j)
                                if (root.shows(modelData.items[j], modelData)) n++
                            return n
                        }
                        width: sections.width
                        spacing: Ui.s2
                        visible: shown > 0
                        RowLayout {
                            spacing: Ui.s2
                            Icon { name: sec.modelData.icon; size: 14; color: Skin.c.accent }
                            Text {
                                text: sec.modelData.title
                                color: Skin.c.text
                                font.pixelSize: Ui.textSmall
                                font.weight: Font.DemiBold
                                font.capitalization: Font.AllUppercase
                            }
                            Text {
                                visible: !!sec.modelData.group
                                text: sec.modelData.group || ""
                                color: Skin.c.textDim
                                font.pixelSize: Ui.textSmall
                            }
                        }
                        Flow {
                            width: parent.width
                            spacing: Ui.s2
                            Repeater {
                                model: sec.modelData.items
                                delegate: Rectangle {
                                    id: card
                                    required property var modelData
                                    readonly property bool on: root.chosen === modelData.key
                                    visible: root.shows(modelData, sec.modelData)
                                    width: Math.floor((sections.width - Ui.s2 * (root.columns - 1)) / root.columns)
                                    height: 54
                                    radius: Ui.radiusSmall
                                    color: on ? Skin.c.accentSoft : hover.hovered ? Skin.c.cardHover : Skin.c.card
                                    border.width: on ? 2 : 1
                                    border.color: on ? Skin.c.accent : Skin.c.line
                                    Behavior on color { ColorAnimation { duration: Ui.quick } }
                                    RowLayout {
                                        anchors.fill: parent
                                        anchors.margins: Ui.s2
                                        spacing: Ui.s2
                                        Rectangle {
                                            Layout.preferredWidth: 30; Layout.preferredHeight: 30
                                            radius: 8
                                            color: card.on ? Skin.c.accent : Skin.c.raised
                                            Icon {
                                                anchors.centerIn: parent
                                                name: sec.modelData.icon
                                                size: 16
                                                color: card.on ? Skin.c.textOnAccent : Skin.c.accent
                                            }
                                        }
                                        Text {
                                            Layout.fillWidth: true
                                            text: card.modelData.name
                                            color: Skin.c.text
                                            font.pixelSize: Ui.textSmall + 1
                                            font.weight: card.on ? Font.DemiBold : Font.Normal
                                            // a long word ("Bewegungsunschärfe") breaks rather than being cut
                                            wrapMode: Text.WrapAtWordBoundaryOrAnywhere
                                            maximumLineCount: 3
                                        }
                                    }
                                    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
                                    TapHandler { onTapped: root.picked(card.modelData.key) }
                                    Accessible.role: Accessible.Button
                                    Accessible.name: card.modelData.name
                                }
                            }
                        }
                    }
                }
            }
        }
        Label {
            anchors.centerIn: parent
            visible: root.found === 0
            dim: true
            text: qsTr("effects.nothing_found")
        }
    }
}
