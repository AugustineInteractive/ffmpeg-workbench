"""gui/kit/part.py - a group of a page's settings with its own QML (Tk's
panels: a box of settings that owned its widgets and variables).

    class AutoStop(Part):
        def __init__(self) -> None:
            super().__init__()
            self.on = BooleanVar(False)          # saved as "autostop.on" (the page's attribute)

    // QML
    Check { variable: page.parts.autostop.vars.on }

Its Vars are found by settings capture through the page's attribute (presets,
job files and Builder recipes save them as ``<attribute>.<name>``).  A part
that shows more (texts, states) declares its own ``changed = Signal()`` for its
Properties' notify (a signal of a base class can't be a Property's notify, and
one redeclared under the same name breaks it)."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject

from gui.kit.var import Var


class Part(QObject):
    page_part = True  # the page's QML sees it as page.parts.<attribute>

    def _g_vars(self) -> dict[str, QObject]:
        return {k: v for k, v in vars(self).items() if isinstance(v, Var)}

    # every Var is made in __init__, before the QML reads them
    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
