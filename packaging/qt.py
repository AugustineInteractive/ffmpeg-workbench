"""packaging/qt.py - the Qt the packages ship: PySide6 (LGPL), trimmed.

PySide6-Essentials has everything the window uses but sound and video playback,
which come from PySide6-Addons (QtMultimedia and Qt's own LGPL FFmpeg libraries).
Only that part of Addons is taken.  Then what the app never loads goes: Qt
Designer, the help system, SQL, the test modules, Qt Quick Controls' other styles
(the app draws its own, on the Basic style), the Wayland compositor, the virtual
keyboard, and the platforms that are for embedded boards.  Wheels store a
library's symlinks as copies (libavcodec.so, .so.63, .so.63.1.102): one copy is
kept, under the name the others load it by.

    folder = qt.build("linux")      # or "windows": build/release-<which>-qt, ready to copy into libs/

The wheels are pinned with their SHA-256 in packaging/qt-libs.txt."""

from __future__ import annotations

import fnmatch
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PYSIDE_VERSION = "6.12.1"

_PLATFORMS = {
    "linux": ["manylinux_2_34_x86_64", "manylinux_2_28_x86_64", "manylinux_2_17_x86_64"],
    "windows": ["win_amd64"],
}

#: what goes, under PySide6/ (glob patterns, "/" separated); both systems
DROP = (
    # Python modules for parts the app doesn't use
    "QtDesigner.*", "QtHelp.*", "QtUiTools.*", "QtSql.*", "QtTest.*", "QtQuickTest.*",
    "QtLabsStyleKit.*", "QtQmlFeatures.*", "QtXml.*", "QtOpenGLWidgets.*",
    "QtSvgWidgets.*", "QtPrintSupport.*", "QtQuickWidgets.*", "QtConcurrent.*", "QtDBus.*",
    "*.pyi", "include/*", "typesystems/*", "glue/*", "scripts/*", "examples/*", "doc/*",
    "Qt/metatypes/*", "Qt/libexec/*", "Qt/include/*", "Qt/mkspecs/*", "Qt/modules/*",
    "Qt/lib/cmake/*", "Qt/lib/metatypes/*", "Qt/lib/pkgconfig/*", "Qt/lib/*.prl",
    # tools for building apps, not running them (Windows keeps them beside the DLLs)
    "designer*", "linguist*", "lrelease*", "lupdate*", "qmlformat*", "qmllint*", "qmlls*",
    "qmlcachegen*", "qmltyperegistrar*", "rcc*", "uic*", "qsb*", "balsam*", "svgtoqml*",
    "assistant*", "*.exe",
    # Qt libraries nothing here loads
    "Qt/lib/*Qt6Designer*", "Qt/lib/*Qt6Help*", "Qt/lib/*Qt6UiTools*", "Qt/lib/*Qt6Sql*",
    "Qt/lib/*Qt6Test*", "Qt/lib/*Qt6QuickTest*", "Qt/lib/*Qt6QmlCompiler*",
    "Qt/lib/*Qt6WaylandCompositor*", "Qt/lib/*Qt6WaylandEgl*", "Qt/lib/*Qt6VirtualKeyboard*",
    "Qt/lib/*Qt6LabsStyleKit*", "Qt/lib/*Qt6LabsWavefrontMesh*", "Qt/lib/*Qt6QmlDesignSupport*",
    "Qt/lib/*Qt6QuickShapesDesignHelpers*", "Qt/lib/*Qt6Eglfs*", "Qt/lib/*Qt6EglFs*",
    "Qt/lib/*Qt6QuickControls2Material*", "Qt/lib/*Qt6QuickControls2Universal*",
    "Qt/lib/*Qt6QuickControls2Fusion*", "Qt/lib/*Qt6QuickControls2Imagine*",
    "Qt/lib/*Qt6QuickControls2FluentWinUI3*",
    "Qt6Designer*", "Qt6Help*", "Qt6UiTools*", "Qt6Sql*", "Qt6Test*", "Qt6QuickTest*",
    "Qt6QmlCompiler*", "Qt6VirtualKeyboard*", "Qt6LabsStyleKit*", "Qt6QuickControls2Material*",
    "Qt6QuickControls2Universal*", "Qt6QuickControls2Fusion*", "Qt6QuickControls2Imagine*",
    "Qt6QuickControls2FluentWinUI3*",
    # QML modules nothing here imports
    "Qt/qml/QtTest/*", "Qt/qml/QtWayland/*", "Qt/qml/QtQuick/VirtualKeyboard/*",
    "Qt/qml/QtQuick/Scene2D/*", "Qt/qml/QtQuick/Scene3D/*", "Qt/qml/QtQuick/Controls/designer/*",
    "Qt/qml/QtQuick/Controls/Material/*", "Qt/qml/QtQuick/Controls/Universal/*",
    "Qt/qml/QtQuick/Controls/Fusion/*", "Qt/qml/QtQuick/Controls/Imagine/*",
    "Qt/qml/QtQuick/Controls/FluentWinUI3/*", "Qt/qml/QtQuick/tooling/*", "Qt/qml/QtQuick/Pdf/*",
    "qml/QtTest/*", "qml/QtWayland/*", "qml/QtQuick/VirtualKeyboard/*", "qml/QtQuick/Scene2D/*",
    "qml/QtQuick/Scene3D/*", "qml/QtQuick/Controls/designer/*", "qml/QtQuick/Controls/Material/*",
    "qml/QtQuick/Controls/Universal/*", "qml/QtQuick/Controls/Fusion/*",
    "qml/QtQuick/Controls/Imagine/*", "qml/QtQuick/Controls/FluentWinUI3/*",
    "qml/QtQuick/tooling/*", "qml/QtQuick/Pdf/*",
    # plugins for embedded boards, servers, databases, design tools
    "Qt/plugins/designer/*", "Qt/plugins/sqldrivers/*", "Qt/plugins/qmltooling/*",
    "Qt/plugins/egldeviceintegrations/*", "Qt/plugins/wayland-graphics-integration-server/*",
    "Qt/plugins/platforms/*qvnc*", "Qt/plugins/platforms/*qlinuxfb*", "Qt/plugins/platforms/*qeglfs*",
    "Qt/plugins/platforms/*qminimalegl*", "Qt/plugins/platforms/*qvkkhrdisplay*",
    "Qt/plugins/platforminputcontexts/*virtualkeyboard*",
    "plugins/designer/*", "plugins/sqldrivers/*", "plugins/qmltooling/*",
    "plugins/platforms/qdirect2d*", "plugins/platforminputcontexts/*virtualkeyboard*",
)  # fmt: skip

#: from PySide6-Addons, only these (QtMultimedia and the FFmpeg libraries it brings)
ADDONS_KEEP = (
    "QtMultimedia.*",
    "Qt/lib/*Qt6Multimedia*", "Qt/lib/*Qt6FFmpegStub*", "Qt/lib/libav*", "Qt/lib/libsw*",
    "Qt/plugins/multimedia/*", "Qt/qml/QtMultimedia/*",
    "Qt6Multimedia*", "avcodec*", "avformat*", "avutil*", "swresample*", "swscale*",
    "plugins/multimedia/*", "qml/QtMultimedia/*",
)  # fmt: skip

#: Qt's own translations kept (its file dialogs, its QML messages); the app has its own
TRANSLATIONS_KEEP = ("qtbase_*", "qtdeclarative_*", "qtmultimedia_*")


def _matches(rel: str, patterns: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatch(rel, p) for p in patterns)


def _pip(args: list[str]) -> None:
    subprocess.run([sys.executable, "-m", "pip", *args], check=True)


def _wheel_args(which: str) -> list[str]:
    out = ["--only-binary=:all:", "--no-deps", "--python-version", "3.14", "--implementation", "cp"]
    out += ["--abi", "abi3", "--abi", "cp314", "--abi", "none"]
    for p in _PLATFORMS[which]:
        out += ["--platform", p]
    return out


def _addons(which: str, target: str, wheels: str) -> None:
    """The multimedia part of PySide6-Addons, into *target*."""
    _pip(["download", "--quiet", "--disable-pip-version-check", "-d", wheels, *_wheel_args(which),
          "--require-hashes", "-r", os.path.join(ROOT, "packaging", f"qt-addons-{which}.txt")])  # fmt: skip
    wheel = next(
        os.path.join(wheels, f)
        for f in os.listdir(wheels)
        if f.lower().startswith("pyside6_addons")
    )
    with zipfile.ZipFile(wheel) as zf:
        for name in zf.namelist():
            if not name.startswith("PySide6/") or name.endswith("/"):
                continue
            rel = name[len("PySide6/") :]
            if _matches(rel, ADDONS_KEEP):
                zf.extract(name, target)


def _trim(pyside: str) -> None:
    for dirpath, _dirs, files in os.walk(pyside):
        for f in files:
            rel = os.path.relpath(os.path.join(dirpath, f), pyside).replace(os.sep, "/")
            drop = _matches(rel, DROP)
            if not drop and "/translations/" in f"/{rel}" and rel.endswith(".qm"):
                drop = not _matches(os.path.basename(rel), TRANSLATIONS_KEEP)
            if drop:
                os.remove(os.path.join(dirpath, f))
    for dirpath, dirs, files in os.walk(pyside, topdown=False):  # empty folders left behind
        if not dirs and not files:
            os.rmdir(dirpath)


_VERSIONED = re.compile(r"^(lib[^/]+?\.so)(\.\d+)*$")


def _one_copy(pyside: str) -> None:
    """lib.so, lib.so.63, lib.so.63.1.102 (copies, in a wheel): keep the one the
    others load (its SONAME, the shortest name with a version: lib.so.63)."""
    lib = os.path.join(pyside, "Qt", "lib")
    if not os.path.isdir(lib):
        return
    groups: dict[str, list[str]] = {}
    for f in os.listdir(lib):
        m = _VERSIONED.match(f)
        if m:
            groups.setdefault(m.group(1), []).append(f)
    for names in groups.values():
        if len(names) < 2:
            continue
        versioned = sorted(
            (n for n in names if n.count(".so.") == 1 and n.split(".so.")[1].isdigit()), key=len
        )
        keep = versioned[0] if versioned else min(names, key=len)
        for n in names:
            if n != keep:
                os.remove(os.path.join(lib, n))


def build(which: str) -> str:
    """The trimmed PySide6 for *which* ("linux" or "windows"): a folder holding
    PySide6/ and shiboken6/, to copy into the app's libs/."""
    target = os.path.join(ROOT, "build", f"release-{which}-qt")
    shutil.rmtree(target, ignore_errors=True)
    os.makedirs(target)
    _pip(["install", "--quiet", "--disable-pip-version-check", "--no-compile", "--target", target,
          *_wheel_args(which), "--require-hashes", "-r", os.path.join(ROOT, "packaging", f"qt-libs-{which}.txt")])  # fmt: skip
    with tempfile.TemporaryDirectory() as wheels:
        _addons(which, target, wheels)
    pyside = os.path.join(target, "PySide6")
    _trim(pyside)
    _one_copy(pyside)
    shutil.rmtree(os.path.join(target, "bin"), ignore_errors=True)  # pip's console scripts
    for dirpath, dirs, _files in os.walk(target):  # compiled files remember the build machine
        for d in [d for d in dirs if d == "__pycache__"]:
            shutil.rmtree(os.path.join(dirpath, d))
    return target


# ── Linux: X11 libraries Qt needs that a system may lack ───────────────────────

DEBIAN = "https://deb.debian.org/debian/"
#: Debian 11's builds (old enough for every system 1.5 runs on), (pool path, SHA-256)
XCB_DEBS = (
    ("pool/main/x/xcb-util-cursor/libxcb-cursor0_0.1.1-4_amd64.deb", "bab731cd0143303f77461dd0a03ad20807bd3d767d5d6af6a11ff99c3b7aeac3"),
    ("pool/main/x/xcb-util-wm/libxcb-icccm4_0.4.1-1.1_amd64.deb", "f323194cb04cd4e5ae064fafec39db6dcf8a431cbd65a0bc53fa6c359862d8ff"),
    ("pool/main/x/xcb-util/libxcb-util1_0.4.0-1+b1_amd64.deb", "4c48af51fb2ac1be0490067e7450aeda27bf6c6c395165de02199eee4835336f"),
    ("pool/main/x/xcb-util-image/libxcb-image0_0.4.0-1+b3_amd64.deb", "36a381bb18c9f349a53457c66b3d1825631f3e50c4f6c12326cf05257302172d"),
    ("pool/main/x/xcb-util-keysyms/libxcb-keysyms1_0.4.0-1+b2_amd64.deb", "aed1436db9a3e63b10d00c4ed16248b5c82b5dd2963a83a761f406af65eb4b49"),
    ("pool/main/x/xcb-util-renderutil/libxcb-render-util0_0.3.9-1+b1_amd64.deb", "be4b38a63e65c84e2f1322f044d05a9baa677e0f3dc68b742a0a109a3ff40ae9"),
    ("pool/main/libx/libxkbcommon/libxkbcommon-x11-0_1.0.3-2_amd64.deb", "c786f80d1a5405e96167ebbebdd7d100b356c0a3ae0f87fb6f65f05f2e723f72"),
    ("pool/main/libx/libxcb/libxcb-xkb1_1.14-3_amd64.deb", "91d9359576312d2d868114b49d4fddeb264542fe98d5dbb7bd0b7f61cec86562"),
)  # fmt: skip
#: the libraries they hold (the launcher brings them in only when one is missing)
XCB_LIBS = (
    "libxcb-cursor.so.0", "libxcb-icccm.so.4", "libxcb-util.so.1", "libxcb-image.so.0",
    "libxcb-keysyms.so.1", "libxcb-render-util.so.0", "libxkbcommon-x11.so.0", "libxcb-xkb.so.1",
)  # fmt: skip


def _download(url: str, path: str, sha: str) -> str:
    import hashlib
    import urllib.request

    if not os.path.isfile(path) or hashlib.sha256(Path(path).read_bytes()).hexdigest() != sha:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with urllib.request.urlopen(url, timeout=120) as r:
            data = r.read()
        if hashlib.sha256(data).hexdigest() != sha:
            raise SystemExit(f"{url}: SHA-256 mismatch")
        with open(path, "wb") as fh:
            fh.write(data)
    return path


def xcb_fallback() -> str:
    """A folder with :data:`XCB_LIBS` (MIT/X11 licence), taken from Debian 11's packages."""
    import io
    import tarfile

    out = os.path.join(ROOT, "build", "release-linux-xcb")
    if all(os.path.isfile(os.path.join(out, lib)) for lib in XCB_LIBS):
        return out
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    for pool, sha in XCB_DEBS:
        deb = _download(
            DEBIAN + pool, os.path.join(ROOT, "build", "downloads", os.path.basename(pool)), sha
        )
        data = Path(deb).read_bytes()
        pos = 8  # an ar archive: find data.tar.*
        while pos < len(data):
            name = data[pos : pos + 16].decode().strip().rstrip("/")
            length = int(data[pos + 48 : pos + 58].decode().strip())
            body = data[pos + 60 : pos + 60 + length]
            pos += 60 + length + (length % 2)
            if not name.startswith("data.tar"):
                continue
            with tarfile.open(fileobj=io.BytesIO(body)) as tf:
                by_name = {os.path.basename(m.name): m for m in tf.getmembers()}
                for base, m in by_name.items():
                    if base in XCB_LIBS:
                        target = m
                        while target.issym():  # the library file the SONAME link points at
                            target = by_name[os.path.basename(target.linkname)]
                        src = tf.extractfile(target)
                        if src is not None:
                            with open(os.path.join(out, base), "wb") as fh:
                                fh.write(src.read())
    missing = [lib for lib in XCB_LIBS if not os.path.isfile(os.path.join(out, lib))]
    if missing:
        raise SystemExit(f"not in the packages: {missing}")
    with open(os.path.join(out, "README.txt"), "w", encoding="utf-8") as fh:
        fh.write(
            "X11 libraries Qt needs that some systems don't have installed (MIT/X11 licence,\n"
            "https://xcb.freedesktop.org, https://xkbcommon.org), from Debian 11's packages.\n"
            "They are used only when the system lacks one.\n"
        )
    return out


def size(folder: str) -> int:
    return sum(os.path.getsize(os.path.join(d, f)) for d, _s, fs in os.walk(folder) for f in fs)


if __name__ == "__main__":
    for w in sys.argv[1:] or ["linux"]:
        out = build(w)
        print(f"{w}: {out}  {size(out) / 1e6:.0f} MB")
        if w == "linux":
            print("xcb:", xcb_fallback(), sorted(os.listdir(xcb_fallback())))
