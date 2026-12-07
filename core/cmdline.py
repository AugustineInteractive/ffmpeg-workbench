"""
core/cmdline.py  -  FFmpeg commands that fit on any command line

A command line has limits: Windows takes at most 32,767 characters for the
whole of it (CreateProcess), Linux at most 128 KiB for one argument.  A collage
of a hundred clips, or a long timeline, makes a filter graph long enough to
pass them.  Such a command gets its filter graphs from files instead: FFmpeg
(7 and later) reads an option's value from a file when its name starts with
a slash - ``-/filter_complex graph.txt`` (``-filter_complex_script`` is
deprecated).  Short commands are left exactly as they are.

``fit(argv, folder)`` makes the decision; ``core.ffmpeg.run`` applies it to
every command just before it starts, after every other change to the
command, and removes the files when it ends.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import sys
from collections.abc import Callable, Generator, Sequence

#: Windows' limit for a whole command line, in UTF-16 code units
WINDOWS_LIMIT = 32_767
#: the most a command may be before its graphs go to files: room is left for
#: what is added on the way to the program (the encoder fix-ups in core.proc)
BUDGET = 30_000
#: the longest one argument may be anywhere (Linux: 128 KiB, less some room)
ARG_BUDGET = 120_000
#: options whose value is a filter graph (FFmpeg reads each from a file as "-/<name>")
GRAPH_OPTIONS = frozenset({"-filter_complex", "-lavfi", "-vf", "-af", "-filter:v", "-filter:a"})


def _arg_length(arg: str) -> int:
    """How long *arg* is on a Windows command line (as Python's subprocess
    writes it: quoted when it has spaces, a quote escaped with the backslashes
    before it doubled), characters past U+FFFF as two, and the space after it."""
    quoted = not arg or " " in arg or "\t" in arg
    n = backslashes = 0
    for ch in arg:
        if ch == "\\":
            backslashes += 1
            continue
        n += 2 * backslashes + 2 if ch == '"' else backslashes + (2 if ord(ch) > 0xFFFF else 1)
        backslashes = 0
    n += backslashes * (2 if quoted else 1)
    return n + (2 if quoted else 0) + 1


def command_length(argv: Sequence[str]) -> int:
    """The length of *argv* as one Windows command line (an upper bound)."""
    return sum(_arg_length(a) for a in argv)


def too_long(argv: Sequence[str], budget: int = BUDGET) -> bool:
    """True when *argv* won't fit on a command line everywhere."""
    return command_length(argv) > budget or any(len(a.encode()) > ARG_BUDGET for a in argv)


def graphs_to_files(argv: Sequence[str], folder: str) -> list[str]:
    """*argv* with each filter graph written to a file in *folder* and read from
    there (``-filter_complex G`` becomes ``-/filter_complex <folder>/graph1.txt``)."""
    out: list[str] = []
    i, n = 0, 0
    while i < len(argv):
        arg = argv[i]
        if arg in GRAPH_OPTIONS and i + 1 < len(argv):
            n += 1
            path = os.path.join(folder, f"graph{n}.txt")
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(argv[i + 1])
            out += [f"-/{arg[1:]}", path]
            i += 2
            continue
        out.append(arg)
        i += 1
    return out


def fit(
    argv: Sequence[str], folder: Callable[[], str], budget: int = BUDGET
) -> tuple[list[str], str | None]:
    """(*argv* as it can be run, the folder made for its graph files or None):
    the command itself when it is short enough, otherwise with its graphs in
    files in a folder from *folder()* (the caller removes it afterwards)."""
    if not too_long(argv, budget):
        return list(argv), None
    if not any(a in GRAPH_OPTIONS for a in argv):
        return list(argv), None
    made = folder()
    return graphs_to_files(argv, made), made


@contextlib.contextmanager
def fitted(argv: Sequence[str]) -> Generator[list[str]]:
    """*argv* as it can be run (see :func:`fit`) while the ``with`` lasts; its
    graph files, if it needed any, are removed afterwards."""
    from core.paths import temp_dir

    ready, made = fit(argv, lambda: temp_dir("graph_"))
    try:
        yield ready
    finally:
        if made:
            shutil.rmtree(made, ignore_errors=True)


def fits_at_all(argv: Sequence[str], *, windows: bool | None = None) -> bool:
    """Whether *argv* can be run on this system (*windows*: as on Windows) once
    its graphs are in files - with very many inputs in long folders, the
    inputs alone can be too much for Windows."""
    on_windows = sys.platform == "win32" if windows is None else windows
    rest = [a for i, a in enumerate(argv) if not (i and argv[i - 1] in GRAPH_OPTIONS)]
    if on_windows:
        return command_length(rest) + 300 <= WINDOWS_LIMIT  # 300: a graph file's path
    return not any(len(a.encode()) > ARG_BUDGET for a in rest)
