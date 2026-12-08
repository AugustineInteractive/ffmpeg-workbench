import QtQuick
import WbCore
import Wb

// A Preview that can play just a part of the video (the selection, a clip):
// with sound in Qt's own player when it can, else FFmpeg's frames for that long.
// The page (owner) gives streamRange(start, end) for the second case.
//   ClipPreview { id: pv; preview: page.parts.preview; owner: root.page }
//   pv.playRange(2.0, 5.5)
Preview {
    id: root
    property var owner: null   // the page (streamRange)
    property real _startAt: -1
    property real _stopAt: -1

    function playRange(start, end) {
        if (!preview || preview.source === "" || end <= start) return
        stop()
        _startAt = start
        _stopAt = end
        preview.show(start)
    }

    Connections {
        target: root.preview
        function onFrameShown(at) {
            if (root._startAt >= 0 && Math.abs(at - root._startAt) < 0.05) {
                var start = root._startAt
                root._startAt = -1
                if (root.preview.filtered || !root.canPlayNative) {
                    if (root.owner) root.owner.streamRange(start, root._stopAt)
                    root._stopAt = -1
                } else {
                    root.togglePlay()
                }
                return
            }
            if (root._stopAt >= 0 && root.nativePlaying && at >= root._stopAt) {
                root._stopAt = -1
                root.stop()
            }
        }
    }
}
