"""Command line for scripts and AI assistants

    ffmpeg-workbench --cli tools [--json]          what can be done
    ffmpeg-workbench --cli info FILE [--json]      what a file contains
    ffmpeg-workbench --cli paths [--json]          the bundled FFmpeg, yt-dlp...
    ffmpeg-workbench --cli OPERATION INPUT... [options] [-o OUTPUT] [--json]

(From the source tree: ``python main.py --cli ...``.)

Each operation runs the same code as the matching tool in the app.  Rules:
an input is never changed; an existing file is never replaced unless
--overwrite is given; the result is written to a temporary file first and
renamed only when it succeeded; progress goes to stderr; with --json the
last line on stdout is {"ok": true, "output": ..., ...} or
{"ok": false, "error": ...}.

The operations live in one file per kind (edits, convert, sound, pictures,
privacy, speech, vision); base holds what they share and app the command
line itself.  Importing this package registers every operation, in that order."""

import importlib

from core.cli.app import build_parser, entry, main, tools_catalogue
from core.cli.base import (
    OPERATIONS,
    CliError,
    Ctx,
    Operation,
    describe_file,
    operation,
    output_path,
    part_of,
    tool_paths,
)

# each kind registers its operations on import; this order is the order
# `tools` lists them in
for _kind in ("edits", "convert", "sound", "pictures", "privacy", "speech", "vision"):
    importlib.import_module(f"{__name__}.{_kind}")

__all__ = [
    "OPERATIONS",
    "CliError",
    "Ctx",
    "Operation",
    "build_parser",
    "describe_file",
    "entry",
    "main",
    "operation",
    "output_path",
    "part_of",
    "tool_paths",
    "tools_catalogue",
]
