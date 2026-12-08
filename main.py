"""
main.py - FFmpeg Workbench: where it starts.

``main.py --cli ...`` (or an executable whose name ends in ``-cli``) runs the
command line (core/cli/) and never loads the window code; anything else
opens the window (shell/app.py).
"""

from __future__ import annotations

import argparse
import os
import sys

# The embeddable Python used by the Windows installer runs with a ._pth file,
# which leaves this folder off sys.path: put it back first.
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)


def _wants_cli(argv: list[str]) -> bool:
    exe = os.path.splitext(os.path.basename(sys.executable))[0].lower()
    return argv[:1] == ["--cli"] or exe.endswith("-cli")


def main(argv: list[str] | None = None) -> int:
    args_in = sys.argv[1:] if argv is None else argv
    if _wants_cli(args_in):
        from core.cli import entry

        return entry(args_in)

    import multiprocessing

    multiprocessing.freeze_support()  # PyInstaller on Windows
    args, _unknown = _parser().parse_known_args(args_in)
    if args.no_ai:
        os.environ["CROSSFADER_NO_AI_TEST"] = "1"
    if args.self_test or args.job:
        os.environ.setdefault("CROSSFADER_NO_SOUND", "1")
    if args.self_test:
        os.environ.setdefault("CROSSFADER_NO_NETWORK", "1")
    if args.job:
        return _run_job(args.job, [*args.input, *args.files], args.output or "")
    if args.input or args.output:
        print("--input and --output go with --job FILE", file=sys.stderr)
        return 2

    _prepare()
    from shell.app import App

    app = App()
    if args.self_test:
        from shell import selftest

        app.withdraw()
        code = selftest.run(app)
        app.destroy()
        return code
    if args.files:
        app.after(400, lambda: app.open_paths(args.files))
    app.mainloop()
    return 0


def _parser() -> argparse.ArgumentParser:
    from core import APP_NAME

    parser = argparse.ArgumentParser(prog="ffmpeg-workbench", description=APP_NAME)
    parser.add_argument("files", nargs="*", help="media files to open")
    parser.add_argument("--debug", action="store_true", help="verbose logging to the console")
    parser.add_argument("--self-test", action="store_true", help="check the installation and exit")
    parser.add_argument("--no-ai", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument(
        "--cli",
        action="store_true",
        help="command-line mode, no window (see AGENTS.md); must come first",
    )
    parser.add_argument(
        "--job",
        metavar="FILE",
        help="run a job file (saved from a tool's ★ My presets menu) and exit; needs a display",
    )
    parser.add_argument(
        "--input",
        nargs="+",
        action="extend",
        default=[],
        metavar="FILE",
        help="with --job: the files to run it on (default: the job file's own)",
    )
    parser.add_argument(
        "--output",
        metavar="PATH",
        help="with --job: a folder for the results, or a file name when there is one input",
    )
    return parser


def _prepare() -> None:
    """What the window needs before it is made."""
    _windows_dpi_awareness()
    from core.deps import ensure_libs_on_path

    ensure_libs_on_path()  # the bundled add-ons (drag and drop...) before the window needs them
    from core.i18n import init as init_i18n

    init_i18n()  # before any widget exists


def _run_job(path: str, inputs: list[str], output: str) -> int:
    """``--job FILE``: run it with the window hidden; 0 when every result was made."""
    import tkinter as tk

    from core import automation, user_presets

    try:
        job = user_presets.read_job(path)
        targets = automation.plan_job(inputs or job.inputs, output or job.output)
    except (OSError, ValueError) as exc:
        print(f"{os.path.basename(path)}: {exc}", file=sys.stderr)
        return 1
    _prepare()
    from shell.app import App

    try:
        app = App()
    except tk.TclError as exc:
        print(
            f"--job needs a display (the tools run in the app's own window): {exc}", file=sys.stderr
        )
        return 1
    app.withdraw()
    from shell import job_cli

    try:
        return job_cli.run(app, job, targets)
    finally:
        app.destroy()


def _windows_dpi_awareness() -> None:
    """Sharp text on Windows: tell it we handle DPI ourselves (core/scaling.py)."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # type: ignore[attr-defined]


if __name__ == "__main__":
    sys.exit(main())
