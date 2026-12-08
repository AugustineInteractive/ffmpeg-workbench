"""scripts/qmldir.py - write gui/qml/Wb/qmldir: every component file in the Wb
library (Ui.qml is the one singleton).  Run after adding a component; a test
checks it's up to date."""

from __future__ import annotations

import os

WB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "gui", "qml", "Wb")
SINGLETONS = {"Ui"}
#: loaded by file name only (they import parts of Qt a system may lack)
PRIVATE = {"NativePlayer"}


def text() -> str:
    names = sorted(f[:-4] for f in os.listdir(WB) if f.endswith(".qml") and f[:-4] not in PRIVATE)
    lines = ["module Wb"]
    for n in names:
        lines.append(f"singleton {n} 1.0 {n}.qml" if n in SINGLETONS else f"{n} 1.0 {n}.qml")
    return "\n".join(lines) + "\n"


def main() -> None:
    with open(os.path.join(WB, "qmldir"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text())


if __name__ == "__main__":
    main()
