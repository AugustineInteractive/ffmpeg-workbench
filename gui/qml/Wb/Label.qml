import QtQuick
import WbCore

// Ordinary text in the theme's colour; wraps when given a width.
Text {
    property bool dim: false
    color: dim ? Skin.c.textDim : Skin.c.text
    font.pixelSize: Ui.text
    wrapMode: Text.Wrap
    elide: Text.ElideNone
    textFormat: Text.PlainText
    verticalAlignment: Text.AlignVCenter
    linkColor: Skin.c.accent
}
