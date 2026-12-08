"""gui/app.py - FFmpeg Workbench's window: puts the parts together and runs it.

    from gui import app
    app.run()                     # the window, until it's closed

``build()`` makes everything without showing or running it (tests use it).
"""

from __future__ import annotations

import logging
import os
import sys
from dataclasses import dataclass
from typing import Any

import PySide6.QtQuick  # noqa: F401  # the root object is a QQuickWindow (grabWindow needs it)
from PySide6.QtCore import QObject, Qt, QUrl
from PySide6.QtGui import QFont, QGuiApplication, QIcon
from PySide6.QtQml import (
    QQmlApplicationEngine,
    QQmlEngine,
    qmlRegisterSingletonType,
    qmlRegisterType,
)
from PySide6.QtWidgets import QApplication

from core import APP_ID, i18n, paths, ui
from gui.bridge import Icons, Language, Skin, Strings
from gui.kit import dialogs
from gui.kit.loop import QtLoop
from gui.kit.popups import popups
from gui.shell import Shell
from gui.tools import Tools

logger = logging.getLogger("crossfader.gui")

HERE = os.path.dirname(os.path.abspath(__file__))
QML_DIR = os.path.join(HERE, "qml")
APP_ICON = os.path.join(os.path.dirname(HERE), "assets", "icon.png")


@dataclass
class Window:
    """Everything the running window is made of."""

    app: QApplication
    engine: QQmlApplicationEngine
    shell: Shell
    skin: Skin
    tools: Tools
    language: Language
    strings: Strings
    loop: QtLoop

    @property
    def root(self) -> Any:
        roots = self.engine.rootObjects()
        return roots[0] if roots else None


def _ui_scale() -> None:
    """Settings > Behaviour's interface size ("auto", or a factor like "1.25"): Qt
    scales everything by it, on top of the screen's own scaling."""
    from core import settings

    value = str(settings.UI_SCALE.get()).strip()
    try:
        factor = float(value)
    except ValueError:
        return  # "auto": the screen's scaling alone
    if 0.5 <= factor <= 4.0 and "QT_SCALE_FACTOR" not in os.environ:
        os.environ["QT_SCALE_FACTOR"] = f"{factor:g}"


def _application() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
    _ui_scale()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("FFmpeg Workbench")
    app.setOrganizationName("Augustine Interactive")
    # the .desktop file the menus know it by (Wayland shows its icon and groups windows by it)
    app.setDesktopFileName(APP_ID + (".portable" if paths.is_portable() else ""))
    if os.path.exists(APP_ICON):
        app.setWindowIcon(QIcon(APP_ICON))
    font = app.font()
    if font.pixelSize() <= 0 and font.pointSizeF() < 9.5:
        font.setPointSizeF(10)
        app.setFont(QFont(font))
    return app


_registered: dict[str, QObject] = {}


def _singleton(name: str, obj: QObject) -> None:
    """*obj* as ``name`` in QML (``import WbCore``).  (qmlRegisterSingletonInstance
    breaks QML's own object types in PySide6 6.12; a singleton type doesn't.)"""
    QQmlEngine.setObjectOwnership(obj, QQmlEngine.ObjectOwnership.CppOwnership)
    first = name not in _registered
    _registered[name] = obj
    if first:
        qmlRegisterSingletonType(
            type(obj),
            "WbCore",
            1,
            0,
            name,  # pyright: ignore[reportArgumentType]  # the stub says bytes; it takes str
            lambda _engine: _registered[name],
        )


def _services() -> None:
    """Logging and crash reports first (everything relies on them), then what's
    learned about this computer in the background, and the start-up sound."""
    from core import capabilities, encoders, logs, settings, tasks
    from gui.kit.crash import show_crash

    logs.setup(debug="--debug" in sys.argv)
    logs.install_excepthooks()
    logs.set_presenter(show_crash)
    encoders.detect_in_background()
    capabilities.warm()
    if settings.PLAY_STARTUP_SOUND.get() and not os.environ.get("CROSSFADER_NO_SOUND"):
        from core import chime

        tasks.submit(chime.play, name="chime")


def _types() -> None:
    """The QML types made in Python (``import WbCore``)."""
    if "FrameView" in _registered:
        return
    from gui.kit.frameview import FrameView

    qmlRegisterType(FrameView, "WbCore", 1, 0, "FrameView")  # pyright: ignore[reportCallIssue, reportArgumentType]
    _registered["FrameView"] = QObject()


def _notify_hooks(engine: QQmlApplicationEngine) -> None:
    """core.notify asks the window whether it's in front, and has it flash its
    taskbar button (Windows) when a job ends while it isn't."""
    from PySide6.QtGui import QGuiApplication, QWindow

    from core import notify

    def main_window() -> QWindow | None:
        roots = engine.rootObjects()
        return roots[0] if roots and isinstance(roots[0], QWindow) else None

    def alert() -> None:
        if (win := main_window()) is not None:
            win.alert(0)  # until the window is next in front

    notify.window = notify.Window(
        focused=lambda: QGuiApplication.focusWindow() is not None, alert=alert
    )


def build(show: bool = True, *, install_ui: bool = True) -> Window:
    """The window, made (and shown unless *show* is False) but not yet running.
    *install_ui* False: core.ui is left to the caller (tests host it per test)."""
    app = _application()
    i18n.init()
    loop = QtLoop()
    if install_ui:
        ui.install(loop)
        _services()
    strings = Strings()
    app.installTranslator(strings)
    skin = Skin()
    tools = Tools()
    shell = Shell()
    engine = QQmlApplicationEngine()

    def relabel() -> None:
        """A new language: every text again, in it."""
        engine.retranslate()
        tools.refresh()

    language = Language(on_change=relabel)
    engine.addImageProvider("icon", Icons())
    engine.addImportPath(QML_DIR)
    singletons: tuple[tuple[str, QObject], ...] = (
        ("Skin", skin),
        ("Tools", tools),
        ("App", shell),
        ("Lang", language),
        ("Messages", dialogs.messages),
        ("Popups", popups),
    )
    for name, obj in singletons:
        _singleton(name, obj)
    _types()
    engine.setInitialProperties({"startVisible": show})
    engine.load(QUrl.fromLocalFile(os.path.join(QML_DIR, "Main.qml")))
    if not engine.rootObjects():
        raise RuntimeError("the window's QML could not be loaded (see the log)")
    dialogs.messages.shown = True
    _notify_hooks(engine)
    shell.started(watch_queue=install_ui)
    return Window(app, engine, shell, skin, tools, language, strings, loop)


def shut(window: Window) -> None:
    """Before the program ends: queued background work is dropped and running
    programs stopped (else Python waits for them at exit - a stuck probe would keep
    it open), then the QML goes, while the pages its bindings read still exist (else,
    as Python frees the pages at exit, every binding to one complains)."""
    import shiboken6

    from core import proc, tasks

    tasks.shutdown()
    proc.kill_all()
    if shiboken6.isValid(window.engine):
        shiboken6.delete(window.engine)


def run(files: list[str] | None = None) -> int:
    """The window until it's closed; *files* (from the command line) opened in it."""
    window = build()
    if files:
        window.shell.open_paths([os.path.abspath(f) for f in files])
    code = window.app.exec()
    shut(window)
    if window.shell.restart_wanted():
        from PySide6.QtCore import QProcess

        QProcess.startDetached(sys.executable, sys.argv)
    return code
