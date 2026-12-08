"""devtools/qt_shot.py - a picture of the Qt window, without a screen.

    python devtools/qt_shot.py OUT.png [tool] [--size 1320x860] [--skin Classic] [--lang en_US]

Runs offscreen (software drawing), opens *tool*, waits for it to settle, saves
the window as OUT.png."""

from __future__ import annotations

import argparse
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("tool", nargs="?", default="")
    ap.add_argument("--size", default="1320x860")
    ap.add_argument("--skin", default="")
    ap.add_argument("--lang", default="en_US")
    ap.add_argument("--wait", type=float, default=0.8)
    ap.add_argument("--file", default="", help="a file for the page to open")
    args = ap.parse_args()

    from PySide6.QtCore import QEventLoop, QTimer

    from core import i18n
    from gui import app

    if args.lang:
        i18n.set_language(args.lang)
    window = app.build(show=True)
    if args.skin:
        window.skin.reload(args.skin)
    root = window.root
    w, h = (int(v) for v in args.size.split("x"))
    root.setWidth(w)
    root.setHeight(h)
    if args.tool:
        root.open(args.tool)
        if args.file:
            window.shell.page(args.tool).load_file(os.path.abspath(args.file))

    def pump(seconds: float) -> None:
        loop = QEventLoop()
        QTimer.singleShot(int(seconds * 1000), loop.quit)
        loop.exec()

    pump(args.wait)
    image = root.grabWindow()
    image.save(args.out)
    print(args.out, image.width(), image.height())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
