"""gui - FFmpeg Workbench's window, drawn with Qt Quick (PySide6).

core/ does the work and knows nothing about windows; this package shows it.
``gui.app`` puts the window together, ``gui.kit`` holds what the tool pages share,
``gui.pages`` the tool pages themselves (each a Python half and a QML half) and
``gui/qml`` the QML: the window, and the ``Wb`` component library every page is
built from.
"""
