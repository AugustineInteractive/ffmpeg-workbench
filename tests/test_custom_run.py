"""A custom tab's actions run as Builder steps (core/custom_run.py): the person's
own FFmpeg command, an ffprobe look that passes the file on, and their own
Python code in a Python of its own - in order, each reading the one before."""

import os
import tempfile

import pytest

from core import custom_run as cr
from core import custom_tabs as ct
from core import ffmpeg as ff
from core.ops import chain, chain_run


def _run(steps, src, out):
    workdir = tempfile.mkdtemp(prefix="custom_test_")
    lines: list[str] = []
    ctx = chain_run.LocalContext(lambda _f: None, lambda: False)
    ctx.log = lines.append  # type: ignore[method-assign]
    final = chain.Encode(("-c:v", "libx264", "-crf", "30", "-c:a", "aac"))

    def plan(alone: set[int]) -> list[chain.Pass]:
        return cr.plan(steps, src, out, final, has_audio=True, workdir=workdir)

    rc = chain_run.execute(plan, ctx, src=src, final=final, duration=None, check=False)
    return rc, lines


@pytest.mark.ffmpeg
def test_command_then_look_then_python(media, outdir):
    small = ct.fill_command(
        "-i {source} -vf scale={value:w}:-2 -c:v libx264 -crf 30 -c:a aac {output}",
        values={"w": "320"},
    )
    look = ct.fill_command("ffprobe -hide_banner -show_entries stream=width -of csv {source}")
    code = (
        "log('python sees', values['tag'])\n"
        "progress(0.5)\n"
        "run([ffmpeg, '-y', '-v', 'error', '-i', source, '-vf', 'hflip', '-c:a', 'copy', output])\n"
    )
    steps = [
        cr.command_step("shrink", small),
        cr.command_step("look", look),
        cr.python_step("flip", cr.PythonAction(code, {"tag": "hello"}, ".mkv")),
    ]
    out = str(outdir / "custom.mkv")
    rc, lines = _run(steps, media["h264"], out)
    assert rc == 0
    info = ff.probe(out, use_cache=False)
    assert info.require_video().width == 320
    assert any("320" in line for line in lines)  # what ffprobe said
    assert "python sees hello" in lines


@pytest.mark.ffmpeg
def test_python_that_fails_says_why(media, outdir):
    steps = [cr.python_step("oops", cr.PythonAction("raise SystemExit('no thanks')", {}))]
    with pytest.raises(RuntimeError):
        _run(steps, media["h264"], str(outdir / "nothing.mp4"))
    assert not os.path.exists(outdir / "nothing.mp4")


def test_python_is_stopped_when_cancelled_or_too_slow(tmp_path):
    lines: list[str] = []
    action = cr.PythonAction("import time\nlog('started')\ntime.sleep(30)\n", {}, timeout=1.0)
    rc = cr.run_python(action, "", str(tmp_path / "x"), lines.append, lambda: False)
    assert rc != 0 and "started" in lines and any("stopped after" in x for x in lines)
    rc = cr.run_python(
        cr.PythonAction("import time\ntime.sleep(30)\n", {}), "", "", lines.append, lambda: True
    )
    assert rc == -1


def test_python_gets_its_inputs_and_nothing_is_pasted_into_code(tmp_path):
    lines: list[str] = []
    tricky = "'); import os; os._exit(9) #"
    code = "log(source)\nlog(values['v'])\nlog(output)\n"
    rc = cr.run_python(
        cr.PythonAction(code, {"v": tricky}),
        tricky,
        str(tmp_path / "o.mp4"),
        lines.append,
        lambda: False,
    )
    assert rc == 0
    assert lines == [tricky, tricky, str(tmp_path / "o.mp4")]
