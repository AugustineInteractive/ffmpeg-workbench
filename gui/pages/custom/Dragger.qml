import QtQuick
import WbCore

// What a palette chip and a block card share: the item a person drags (it
// floats over the editor while dragged and goes back after); *moved* while it
// moves, *released* when let go (its own place: the editor works out where).
MouseArea {
    id: root
    property Item target: null          // the item that moves
    property Item floatOver: null       // where it floats while dragged
    signal moved()
    signal dropped()
    hoverEnabled: true
    cursorShape: drag.active ? Qt.ClosedHandCursor : Qt.OpenHandCursor
    drag.target: target
    drag.threshold: 6
    property var _home: null
    property real _x: 0
    property real _y: 0
    drag.onActiveChanged: {
        if (drag.active) {
            _home = target.parent
            _x = target.x
            _y = target.y
            var p = target.mapToItem(floatOver, 0, 0)
            target.parent = floatOver
            target.x = p.x
            target.y = p.y
            target.z = 1000
        }
    }
    onPositionChanged: if (drag.active) moved()
    onReleased: {
        if (_home === null) return
        var home = _home
        _home = null
        root.dropped()
        target.parent = home
        target.x = _x
        target.y = _y
        target.z = 0
    }
}
