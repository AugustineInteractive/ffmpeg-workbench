"""core/separator.py - the AI stem separator (the ``audio-separator`` program) the
Laugh Track Remover can use: where it is, and how to install it for the graphics
card this machine has.  Nothing here is bundled: the person installs it."""

from __future__ import annotations

import glob
import os
import sys

from core.hardware import APP_ROOT, find_binary

#: an audio-separator.exe the person copied into the app's bin folder (only looked
#: for: an installed app's folder can't be written to).  tabs/bin is where 1.4
#: looked, by mistake; still looked at so a copy put there keeps working.
COPIED_EXES = (
    os.path.join(APP_ROOT, "bin", "audio-separator.exe"),
    os.path.join(APP_ROOT, "tabs", "bin", "audio-separator.exe"),
)


def install_notes(gpu_type: str) -> str:
    """How to install the separator, for *gpu_type* ("nvidia", "amd" or "")."""
    if gpu_type == "nvidia":
        install_cmds = (
            "1. Install the Nvidia CUDA version of PyTorch (Run in terminal):\n"
            "   pip uninstall torch -y\n"
            "   pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121\n\n"
            "2. Install the AI separator tool:\n"
            "   pip install audio-separator[gpu]"
        )
    elif gpu_type == "amd":
        install_cmds = (
            "1. Install the AMD DirectML version of PyTorch (Run in terminal):\n"
            "   pip uninstall torch -y\n"
            "   pip install torch-directml\n\n"
            "2. Install the AI separator tool for AMD:\n"
            "   pip install audio-separator[env]\n"
            "   pip install onnxruntime-directml"
        )
    else:
        install_cmds = (
            "1. Install the standard CPU version of PyTorch (Run in terminal):\n"
            "   pip uninstall torch -y\n"
            "   pip install torch torchvision torchaudio\n\n"
            "2. Install the AI separator tool:\n"
            "   pip install audio-separator[cpu]"
        )
    return (
        "To use this experimental AI engine, you must install the required packages:\n\n"
        f"{install_cmds}\n\n"
        "3. (Optional) For maximum stability, locate the generated 'audio-separator.exe'\n"
        "   and copy it directly into this application's /bin/ folder."
    )


def _pip_script_dirs() -> list[str]:
    """Where pip puts scripts: beside this Python, and (Windows) --user and the Store's."""
    dirs = [
        os.path.join(os.path.dirname(sys.executable), "Scripts"),
        os.path.join(os.path.dirname(sys.executable), "bin"),
    ]
    if os.name == "nt":
        localappdata = os.environ.get("LOCALAPPDATA", "")
        appdata = os.environ.get("APPDATA", "")
        if localappdata:
            store = os.path.join(
                localappdata, "Packages", "PythonSoftware*", "LocalCache", "local-packages"
            )
            dirs.extend(glob.glob(os.path.join(store, "Python3*", "Scripts")))
        if appdata:
            dirs.extend(glob.glob(os.path.join(appdata, "Python", "Python3*", "Scripts")))
    return dirs


def find_separator() -> str | None:
    """The audio-separator program: a copy in the app's folder, the app's own tools,
    the PATH, then where pip puts scripts."""
    if os.environ.get("CROSSFADER_NO_AI_TEST") == "1":  # development: act as if missing
        return None
    for copied in COPIED_EXES:
        if os.path.exists(copied):
            return copied
    found = find_binary("audio-separator")
    if found:
        return found
    exe_name = "audio-separator.exe" if os.name == "nt" else "audio-separator"
    for d in _pip_script_dirs():
        candidate = os.path.join(d, exe_name)
        if os.path.exists(candidate):
            return candidate
    return None
