"""Timeline Editor: the project's sound while it plays live.

FFmpeg mixes the sound from the playhead on (core/timeline.py live_sound_cmd)
as raw 16-bit stereo; a worker reads it a little ahead and the system's sound
output (Qt's QAudioSink) takes it as fast as it plays.  No sound output, or
CROSSFADER_NO_SOUND set (tests): it stays quiet and the picture plays alone."""

from __future__ import annotations

import logging
import os
import threading
import time

from PySide6.QtCore import QIODevice, QTimer
from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QMediaDevices

from core import proc as _proc
from core import tasks
from core.timeline import LIVE_RATE

logger = logging.getLogger("crossfader.gui")

BYTES_PER_SECOND = LIVE_RATE * 4  # 16-bit stereo
AHEAD = BYTES_PER_SECOND  # read at most a second ahead of what's playing


class LiveSound:
    """One stretch of sound playing at a time: :meth:`start` it with FFmpeg's
    command, :meth:`stop` it (a new start stops the last)."""

    def __init__(self) -> None:
        self._gen = 0
        self._lock = threading.Lock()
        self._buf = bytearray()
        self._done = False
        self._sink: QAudioSink | None = None
        self._out: QIODevice | None = None
        self._child: _proc.Popen[bytes] | None = None
        self._timer = QTimer()
        self._timer.setInterval(15)
        self._timer.timeout.connect(self._feed)

    @staticmethod
    def available() -> bool:
        if os.environ.get("CROSSFADER_NO_SOUND"):
            return False
        return not QMediaDevices.defaultAudioOutput().isNull()

    def start(self, cmd: list[str] | None) -> bool:
        """Play what *cmd* makes; False when there's nothing to play it on."""
        self.stop()
        if cmd is None or not self.available():
            return False
        fmt = QAudioFormat()
        fmt.setSampleRate(LIVE_RATE)
        fmt.setChannelCount(2)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        sink = QAudioSink(QMediaDevices.defaultAudioOutput(), fmt)
        sink.setBufferSize(BYTES_PER_SECOND // 5)
        out = sink.start()
        if out is None:
            return False
        self._sink, self._out = sink, out
        with self._lock:
            self._buf.clear()
            self._done = False
        self._gen += 1
        gen = self._gen
        tasks.start_service(lambda: self._read(gen, cmd), name="TimelineSound")
        self._timer.start()
        return True

    def stop(self) -> None:
        self._gen += 1
        self._timer.stop()
        child, self._child = self._child, None
        if child is not None:
            tasks.submit(lambda: _proc.kill_tree(child, grace=0.3), name="TimelineSoundStop")
        sink, self._sink, self._out = self._sink, None, None
        if sink is not None:
            sink.stop()

    def _read(self, gen: int, cmd: list[str]) -> None:
        """Worker thread: FFmpeg's sound into the buffer, a second ahead at most."""
        child = _proc.spawn(cmd, stdout=_proc.PIPE, stderr=_proc.DEVNULL)
        self._child = child
        stdout = child.stdout
        while gen == self._gen and stdout is not None:
            with self._lock:
                full = len(self._buf) >= AHEAD
            if full:
                time.sleep(0.02)
                continue
            chunk = os.read(stdout.fileno(), 16384)  # what's there, without waiting for more
            if not chunk:
                break
            with self._lock:
                self._buf += chunk
        with self._lock:
            self._done = True
        if gen != self._gen:
            _proc.kill_tree(child, grace=0.3)

    def _feed(self) -> None:
        """GUI thread: as much as the sound output will take now."""
        sink, out = self._sink, self._out
        if sink is None or out is None:
            return
        room = sink.bytesFree() // 4 * 4
        with self._lock:
            take = min(room, len(self._buf) // 4 * 4)
            data = bytes(self._buf[:take])
            del self._buf[:take]
            finished = self._done and not self._buf
        if data:
            out.write(data)
        if finished:
            self._timer.stop()
