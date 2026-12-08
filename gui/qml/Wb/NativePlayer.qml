import QtQuick
import QtMultimedia

// The file itself playing, with sound (Qt's player) - loaded by Preview only when
// Qt's multimedia part can load on this system (it needs PulseAudio and VA-API).
Item {
    id: root
    signal moved(real seconds)
    signal ended()
    readonly property bool playing: player.playbackState === MediaPlayer.PlayingState
    function play(url, seconds) {
        player.source = url
        player.position = Math.round(seconds * 1000)
        player.play()
    }
    function stop() {
        var at = player.position / 1000
        player.stop()
        return at
    }
    VideoOutput {
        id: out
        anchors.fill: parent
        fillMode: VideoOutput.PreserveAspectFit
    }
    MediaPlayer {
        id: player
        videoOutput: out
        audioOutput: AudioOutput {}
        onPositionChanged: if (playbackState === MediaPlayer.PlayingState) root.moved(position / 1000)
        onPlaybackStateChanged: if (playbackState === MediaPlayer.StoppedState) root.ended()
    }
}
