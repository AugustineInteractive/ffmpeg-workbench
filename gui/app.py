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
from PySide6.QtQml import QQmlApplicationEngine, QQmlEngine, qmlRegisterSingletonType
from PySide6.QtWidgets import QApplication

from core import i18n, ui
from gui.bridge import Icons, Language, Skin, Strings
from gui.kit import dialogs
from gui.kit.loop import QtLoop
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


def _application() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
    app = QApplication(sys.argv[:1])
    app.setApplicationName("FFmpeg Workbench")
    app.setOrganizationName("Augustine Interactive")
    app.setDesktopFileName("ffmpeg-workbench")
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


def build(show: bool = True) -> Window:
    """The window, made (and shown unless *show* is False) but not yet running."""
    app = _application()
    i18n.init()
    loop = QtLoop()
    ui.install(loop)
    strings = Strings()
    app.installTranslator(strings)
    skin = Skin()
    tools = Tools()
    shell = Shell()
    engine = QQmlApplicationEngine()
    language = Language(on_change=lambda: (engine.retranslate(), tools.refresh()))
    engine.addImageProvider("icon", Icons())
    engine.addImportPath(QML_DIR)
    singletons: tuple[tuple[str, QObject], ...] = (
        ("Skin", skin),
        ("Tools", tools),
        ("App", shell),
        ("Lang", language),
        ("Messages", dialogs.messages),
    )
    for name, obj in singletons:
        _singleton(name, obj)
    engine.setInitialProperties({"startVisible": show})
    engine.load(QUrl.fromLocalFile(os.path.join(QML_DIR, "Main.qml")))
    if not engine.rootObjects():
        raise RuntimeError("the window's QML could not be loaded (see the log)")
    dialogs.messages.shown = True
    return Window(app, engine, shell, skin, tools, language, strings, loop)


def run() -> int:
    window = build()
    code = window.app.exec()
    for page in window.shell.pages().values():
        try:
            page.on_app_closing()
        except Exception:
            logger.exception("closing %s", page)
    return code
