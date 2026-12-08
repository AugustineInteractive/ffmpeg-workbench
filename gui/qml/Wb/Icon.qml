import QtQuick
import WbCore

// A Lucide icon in a colour: Icon { name: "film"; size: 18 }
Image {
    id: root
    property string name: ""
    property int size: 18
    property color color: Skin.c.text
    width: size
    height: size
    visible: name !== ""
    source: name === "" ? "" : "image://icon/" + name + "?color=" + root.color
    sourceSize.width: Math.ceil(size * Screen.devicePixelRatio)
    sourceSize.height: Math.ceil(size * Screen.devicePixelRatio)
    fillMode: Image.PreserveAspectFit
    smooth: true
    asynchronous: false
    cache: true
}
