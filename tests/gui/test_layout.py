"""Every Qt page fits: in German (long words) and right-to-left, at a small window
size, no text is cut short and nothing runs past the page's right edge (the page
scrolls down, never sideways).

Each language is checked in a process of its own, started in that language as the
app would be (pages keep some translated text from when they're first loaded), with
the system's own font and with DejaVu Sans (wide, and the default on many Linux
systems)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap

import pytest

pytestmark = [pytest.mark.qt]

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

#: tool -> texts allowed to be cut short, with why
ALLOWED: dict[str, set[str]] = {}

_SCAN = textwrap.dedent("""
    import json, os, sys
    sys.path.insert(0, {root!r})
    from core import i18n
    i18n.init = lambda: i18n.load_language({lang!r})
    from PySide6.QtCore import QPointF
    from tests.qt_harness import QtHarness
    from core import ui
    from gui import registry
    qt = QtHarness.instance()
    ui.install(qt.window.loop)
    if {font!r}:
        from PySide6.QtGui import QFont, QGuiApplication
        f = QGuiApplication.font()
        f.setFamily({font!r})
        QGuiApplication.setFont(f)
    qt.root.setWidth(980)
    qt.root.setHeight(700)

    def clipped(item, page):
        it = item.parentItem()
        while it is not None and it is not page:
            if it.property("clip") is True:
                return True
            it = it.parentItem()
        return False

    found = {{}}
    for tool in sorted(t.value for t in registry.PAGES):
        qt.open(tool)
        qt.pump(0.3)
        page = qt.item(tool)
        width = page.width()
        bad = []
        for it in qt.items(page):
            if not it.isVisible() or it.width() <= 0 or it.opacity() == 0:
                continue
            text = it.property("text")
            right = it.mapToItem(page, QPointF(it.width(), 0)).x()
            left = it.mapToItem(page, QPointF(0, 0)).x()
            if right > width + 1 and left < width and not clipped(it, page):
                bad.append(f"runs off the page ({{right:.0f}} > {{width:.0f}}): {{text!r}}")
            hint = it.objectName() == "placeholder" or it.metaObject().className().endswith("PlaceholderText")
            if isinstance(text, str) and text and it.property("truncated") is True and not hint:
                bad.append(f"cut short: {{text!r}}")
        if bad:
            found[tool] = bad
    print("RESULT " + json.dumps(found), flush=True)
    os._exit(0)
""")


def _has_font(family: str) -> bool:
    import shutil

    if not shutil.which("fc-list"):
        return False
    out = subprocess.run(["fc-list", ":family"], capture_output=True, text=True).stdout
    return any(family in line for line in out.splitlines())


@pytest.mark.parametrize("font", ["", "DejaVu Sans"])
@pytest.mark.parametrize("lang", ["de_DE", "ar_MSA"])
def test_every_page_fits(lang, font, tmp_path):
    if font and not _has_font(font):
        pytest.skip(f"{font} is not installed")
    env = dict(os.environ)
    for key in ("CONFIG", "DATA", "CACHE", "LOG"):
        env[f"CROSSFADER_{key}_DIR"] = str(tmp_path / key.lower())
    if os.name == "nt":  # Qt's offscreen platform has no fonts on Windows: measure on the real one
        env["CROSSFADER_TEST_QPA"] = "windows"
    res = subprocess.run(
        [sys.executable, "-c", _SCAN.format(root=ROOT, lang=lang, font=font)],
        capture_output=True, text=True, timeout=900, env=env, cwd=ROOT,
    )  # fmt: skip
    line = [ln for ln in res.stdout.splitlines() if ln.startswith("RESULT ")]
    assert line, res.stderr[-3000:]
    found: dict[str, list[str]] = json.loads(line[-1][7:])
    problems = {
        tool: [b for b in bad if not any(a in b for a in ALLOWED.get(tool, ()))]
        for tool, bad in found.items()
    }
    problems = {k: v for k, v in problems.items() if v}
    assert not problems, f"in {lang} ({font or 'system font'}):\n" + "\n".join(
        f"{k}: {v[:5]}" for k, v in problems.items()
    )
