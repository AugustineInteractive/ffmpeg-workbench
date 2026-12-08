"""tests/qt_harness.py - drives the Qt window without a screen.

* Qt draws offscreen (software), so tests never show a window and need no
  display; settings, logs and caches live in a temporary folder.
* Every message the app shows is recorded and answered by the test
  (``answer(0)``: the first button); file dialogs return what the test chose
  (``choose_file(path)``).
* A test opens any tool's page, sets its values, presses buttons (by their text)
  and waits for the render queue to finish.

    h = QtHarness.instance()
    page = h.open("replacer")
    page.src_row.set(media["h264"])
    page.render()
    h.wait_idle()
"""

from __future__ import annotations

import atexit
import json
import os
import tempfile
import time
from collections import deque
from collections.abc import Callable, Iterator, Sequence
from typing import Any

os.environ["QT_QPA_PLATFORM"] = os.environ.get(
    "CROSSFADER_TEST_QPA", "offscreen"
)  # (windows: a real Windows desktop)
os.environ["QT_QUICK_BACKEND"] = "software"
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")


def _isolate(tmpdir: str) -> None:
    """The app's folders and settings in *tmpdir* (unless a worker already has its own)."""
    os.environ.setdefault("CROSSFADER_CONFIG_DIR", tmpdir)
    os.environ.setdefault("CROSSFADER_DATA_DIR", os.path.join(tmpdir, "data"))
    os.environ.setdefault("CROSSFADER_CACHE_DIR", os.path.join(tmpdir, "cache"))
    os.environ.setdefault("CROSSFADER_LOG_DIR", os.path.join(tmpdir, "logs"))
    os.environ.setdefault("CROSSFADER_NO_NETWORK", "1")
    os.environ.setdefault("CROSSFADER_NO_SOUND", "1")
    os.environ.setdefault("CROSSFADER_NO_NOTIFY", "1")  # no desktop notice after a long render
    os.environ["CROSSFADER_NO_POWER"] = "1"  # never sleep or shut down this computer
    path = os.path.join(os.environ["CROSSFADER_CONFIG_DIR"], "settings.json")
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"language": "en_US", "auto_open_output": False}, fh)


class QtHarness:
    _instance: QtHarness | None = None

    @classmethod
    def instance(cls) -> QtHarness:
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self) -> None:
        self.tmpdir = tempfile.mkdtemp(prefix="ffw_qt_test_")
        _isolate(self.tmpdir)
        from core import encoders
        from gui import app
        from gui.kit import dialogs

        # the graphics card's encoders are tried once, now, as the app does at start-up -
        # not in the background of whichever test first opens a page with an encoder
        encoders.working_hw_kinds()

        self.dialogs = dialogs
        self.window = app.build(show=True, install_ui=False)
        self.root = self.window.root
        self.shell = self.window.shell
        self.answers: deque[int] = deque()
        self.picks: deque[Any] = deque()
        self.typed: deque[str | None] = deque()
        self.asked: list[tuple[str, str, str]] = []
        dialogs.handler = self._answer
        dialogs.picker = self._pick
        dialogs.text_handler = self._typed
        atexit.register(self._close)
        from gui.queue_watch import QueueWatch

        # the queue's "when done" is watched as in the app; last session's jobs aren't offered
        self.shell.queue_watch = QueueWatch(
            quit_app=self.shell.quitRequested.emit,
            show_queue=lambda: self.open("encode_queue"),
            set_status=self.shell.set_status,
            start_after=None,
        )
        self.root.setWidth(1320)
        self.root.setHeight(860)
        self.pump(0.2)

    def _close(self) -> None:
        """The window's QML goes first (its bindings read the singletons)."""
        from PySide6.QtCore import QCoreApplication, QEvent

        try:
            self.root.close()
            self.root.deleteLater()
            self.window.engine.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
        except RuntimeError:
            pass

    # ── dialogs ─────────────────────────────────────────────────────────────
    def _answer(self, kind: str, title: str, text: str, buttons: Sequence[str]) -> int:
        self.asked.append((kind, title, text))
        return self.answers.popleft() if self.answers else 0

    def _pick(self, what: str, kind: str) -> Any:
        return self.picks.popleft() if self.picks else ("" if what != "open_many" else [])

    def _typed(self, title: str, text: str, initial: str) -> str | None:
        self.asked.append(("input", title, text))
        return self.typed.popleft() if self.typed else initial

    def type_answer(self, *texts: str | None) -> None:
        """The next questions to type an answer to get these (None: cancelled)."""
        self.typed.extend(texts)

    def answer(self, *indexes: int) -> None:
        """The next messages are answered with these buttons (0: the first)."""
        self.answers.extend(indexes)

    def choose_file(self, *paths: Any) -> None:
        """The next file dialogs pick these (a list for "open many")."""
        self.picks.extend(paths)

    def messages(self, kind: str = "") -> list[str]:
        return [text for k, _t, text in self.asked if not kind or k == kind]

    def reset(self) -> None:
        self.answers.clear()
        self.picks.clear()
        self.typed.clear()
        self.asked.clear()

    # ── the window ──────────────────────────────────────────────────────────
    def open(self, key: str) -> Any:
        """Show *key*'s page; its Python half."""
        self.root.open(key)
        self.pump(0.05)
        return self.shell.page(key)

    def forget(self, key: str) -> None:
        """*key*'s page made again next time it's opened (as when the app starts)."""
        self.root.forget(key)
        page = self.shell._pages.pop(key, None)
        if page is not None:
            page.deleteLater()

    def item(self, key: str) -> Any:
        """*key*'s page as QML drew it (after :meth:`open`)."""
        return self.root.pageItem(key)

    def items(self, under: Any) -> Iterator[Any]:
        """Every QML item under *under*, depth first."""
        stack = [under]
        while stack:
            it = stack.pop()
            yield it
            stack.extend(reversed(it.childItems()))

    def texts(self, key: str) -> list[str]:
        """Every bit of text the page shows (visible or not)."""
        out: list[str] = []
        for it in self.items(self.item(key)):
            text = it.property("text")
            if isinstance(text, str) and text:
                out.append(text)
        return out

    def find_button(self, key: str, text: str) -> Any:
        for it in self.items(self.item(key)):
            if it.metaObject().indexOfMethod("click()") >= 0 and it.property("text") == text:
                return it
        raise LookupError(f"no button {text!r} on {key}")

    def click(self, key: str, text: str) -> None:
        from PySide6.QtCore import QMetaObject

        QMetaObject.invokeMethod(self.find_button(key, text), "click")
        self.pump(0.05)

    def grab(self, path: str) -> None:
        self.root.grabWindow().save(path)

    # ── time ───────────────────────────────────────────────────────────────
    def pump(self, seconds: float = 0.05) -> None:
        from PySide6.QtCore import QCoreApplication, QEventLoop

        end = time.monotonic() + seconds
        while True:
            QCoreApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20)
            if time.monotonic() >= end:
                break
            time.sleep(0.005)

    def wait_for(self, predicate: Callable[[], bool], timeout: float = 60.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.pump(0.05)
            if predicate():
                return
        raise TimeoutError(f"condition not met within {timeout:.0f}s")

    def wait_idle(self, timeout: float = 300.0, settle: float = 0.3) -> None:
        """Until the render queue is empty (and stays so for *settle* seconds)."""
        from core import tasks
        from core.queue_manager import RenderQueueManager

        deadline = time.monotonic() + timeout
        quiet: float | None = None
        while time.monotonic() < deadline:
            self.pump(0.05)
            stats = RenderQueueManager.get_instance().get_stats()
            if stats[0] or stats[1] or tasks.busy():
                quiet = None
                continue
            quiet = quiet or time.monotonic()
            if time.monotonic() - quiet >= settle:
                return
        raise TimeoutError(f"the app did not become idle within {timeout:.0f}s")
