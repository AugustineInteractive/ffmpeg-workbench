import QtQuick
import WbCore
import Wb

// The Mystical skin's falling stars, over the whole window (a theme whose
// Skin.c.stars is on).  They never take a click: everything under them works as
// usual.  How many and how fast are Settings > Appearance's (Skin.starCount,
// Skin.starSpeed), changed live.
Item {
    id: root
    readonly property bool on: !!Skin.c.stars
    readonly property int count: Math.max(10, Skin.starCount)
    readonly property real speed: Skin.starSpeed
    readonly property var chars: ["✦", "✧", "⋆", "·", "˚", "∘", "*"]
    readonly property var colours: ["#E1BEE7", "#CE93D8", "#BA68C8", "#AB47BC", "#F3E5F5", "#D1C4E9", "#B39DDB", "#EDE7F6"]
    property real clock: 0        // seconds of falling, times the speed
    visible: on
    enabled: false
    clip: true

    FrameAnimation {
        running: root.on && root.width > 0 && Qt.application.state !== Qt.ApplicationSuspended
        onTriggered: root.clock += Math.min(frameTime, 0.1) * root.speed
    }

    Repeater {
        model: root.on ? root.count : 0
        delegate: Text {
            id: star
            required property int index
            // each its own: where it starts, how fast it falls, how it drifts
            readonly property real start: Math.random()
            readonly property real rate: (0.5 + Math.random() * 1.3) * 20   // pixels a second
            readonly property real drift: (Math.random() - 0.5) * 0.4 * 20
            readonly property real column: (index + Math.random()) / root.count
            readonly property real span: root.height + 40
            readonly property real fallen: start * span + root.clock * rate
            x: ((column * root.width + root.clock * drift) % root.width + root.width) % root.width
            y: fallen % span - 20
            text: root.chars[Math.floor(Math.random() * root.chars.length)]
            color: root.colours[Math.floor(Math.random() * root.colours.length)]
            font.pixelSize: 10 + Math.floor(Math.random() * 11)
            opacity: 0.9
        }
    }
}
