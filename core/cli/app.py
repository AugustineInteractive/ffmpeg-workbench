"""The command line itself: the argument parser, the tools list, running one
operation and the entry point."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import logging
import os
import sys
import time
from typing import Any

from core import awake
from core.cli.base import OPERATIONS, CliError, Ctx, Result, describe_file, tool_paths

logger = logging.getLogger("crossfader.cli")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="ffmpeg-workbench --cli",
        description="Edit and convert video/audio from the command line (same engine as the "
        "app). Inputs are never changed; outputs never replace existing files "
        "unless --overwrite.",
    )
    sub = ap.add_subparsers(dest="command", metavar="COMMAND")
    t = sub.add_parser("tools", help="list everything that can be done")
    t.add_argument("--json", action="store_true")
    i = sub.add_parser(
        "info", help="describe a media file (streams, HDR, rotation, personal metadata)"
    )
    i.add_argument("file")
    i.add_argument("--json", action="store_true")
    pth = sub.add_parser("paths", help="where the bundled FFmpeg, ffprobe, yt-dlp... are")
    pth.add_argument("--json", action="store_true")
    sub.add_parser("guide", help="print the guide for AI assistants and scripts (AGENTS.md)")
    for op in OPERATIONS.values():
        summary = op.summary.replace("%", "%%")
        p = sub.add_parser(op.name, help=summary, description=summary)
        if op.options:
            op.options(p)
        p.add_argument("-o", "--output", help="output file (or folder); default: next to the input")
        p.add_argument(
            "--overwrite", action="store_true", help="allow replacing an existing output file"
        )
        p.add_argument("--json", action="store_true", help="print the result as JSON (last line)")
    return ap


class _Recorder(argparse.ArgumentParser):
    """A parser that remembers the arguments an operation adds (argparse keeps its list private)."""

    def __init__(self) -> None:
        super().__init__(add_help=False)
        self.added: list[argparse.Action] = []

    def add_argument(self, *args: Any, **kwargs: Any) -> argparse.Action:
        action = super().add_argument(*args, **kwargs)
        self.added.append(action)
        return action


def _describe_option(a: argparse.Action) -> dict[str, Any]:
    return {
        "name": a.option_strings[0] if a.option_strings else a.dest,
        "required": a.required or not a.option_strings,
        "choices": list(a.choices) if a.choices else None,
        "default": a.default if a.default not in (None, False, argparse.SUPPRESS) else None,
        "help": a.help or "",
    }


def tools_catalogue() -> list[dict[str, Any]]:
    """Every operation with its options, for ``tools --json`` (scripts and AI assistants)."""
    out: list[dict[str, Any]] = []
    for op in OPERATIONS.values():
        recorder = _Recorder()
        if op.options:
            op.options(recorder)
        opts = [_describe_option(a) for a in recorder.added]
        out.append(
            {"name": op.name, "category": op.category, "summary": op.summary, "options": opts}
        )
    return out


def _emit(d: Result, *, as_json: bool) -> None:
    """Print a result: one JSON line, or "key: value" lines (an error to stderr)."""
    if as_json:
        print(json.dumps(d, ensure_ascii=False))
    elif d.get("ok"):
        for k, v in d.items():
            if k != "ok":
                print(f"{k}: {v}")
    else:
        print("error: " + d.get("error", "failed"), file=sys.stderr)


def _print_tools(*, as_json: bool) -> None:
    """Every operation, by category (or as JSON)."""
    cat = tools_catalogue()
    if as_json:
        print(json.dumps({"ok": True, "operations": cat}, ensure_ascii=False))
        return
    current = None
    for op in sorted(cat, key=lambda o: (o["category"], o["name"])):
        if op["category"] != current:
            current = op["category"]
            print(f"\n{current}:")
        print(f"  {op['name']:<16} {op['summary']}")
    print("\nDetails: ffmpeg-workbench --cli OPERATION --help")


def _run_operation(args: argparse.Namespace) -> Result:
    """The command's result (info, guide and paths answer without running FFmpeg)."""
    if args.command == "info":
        return describe_file(args.file)
    if args.command == "guide":
        from core.paths import resource_path

        with open(resource_path("AGENTS.md"), encoding="utf-8") as fh:
            print(fh.read())
        return {}
    if args.command == "paths":
        return {"ok": True, **tool_paths()}
    ctx = Ctx(args)
    t0 = time.monotonic()
    try:
        with awake.held():
            res = OPERATIONS[args.command].run(ctx)
    finally:
        ctx.cleanup()
    res.setdefault("seconds", round(time.monotonic() - t0, 2))
    return res


# ── AI tools (the Vision pack) ────────────────────────────────────────────────


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    as_json = getattr(args, "json", False)
    if args.command in (None, "tools"):
        _print_tools(as_json=as_json)
        return 0
    try:
        res = _run_operation(args)
    except (CliError, OSError, ValueError, RuntimeError) as exc:
        _emit({"ok": False, "error": str(exc)}, as_json=as_json)
        return 1
    if res:  # the guide prints itself
        _emit(res, as_json=as_json)
    return 0


def _ensure_streams() -> None:
    """A windowed Windows build has no stdout/stderr: borrow the console of
    the shell that started it (or discard output when there is none)."""
    if sys.stdout is None or sys.stderr is None:
        attached = False
        if sys.platform == "win32":
            try:
                import ctypes

                attached = bool(ctypes.windll.kernel32.AttachConsole(-1))  # ATTACH_PARENT_PROCESS
            except (OSError, AttributeError):
                logger.debug("_ensure_streams: best-effort step failed", exc_info=True)
                attached = False
        target = "CONOUT$" if attached else os.devnull
        # these stay open for the life of the process: they *are* its stdout and stderr
        if sys.stdout is None:
            sys.stdout = open(target, "w", encoding="utf-8", errors="replace", buffering=1)  # noqa: SIM115
        if sys.stderr is None:
            sys.stderr = open(target, "w", encoding="utf-8", errors="replace", buffering=1)  # noqa: SIM115
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):  # JSON and names with any characters
            with contextlib.suppress(ValueError):
                stream.reconfigure(encoding="utf-8", errors="replace")


def entry(argv: list[str]) -> int:
    """Called by main.py before any window code is imported."""
    _ensure_streams()
    os.environ.setdefault("CROSSFADER_NO_NOTIFY", "1")
    while argv[:1] == ["--cli"]:  # ffw-cli.bat adds it too; typing it again is harmless
        argv = argv[1:]
    try:
        return main(argv)
    except KeyboardInterrupt:
        print("cancelled", file=sys.stderr)
        return 130
