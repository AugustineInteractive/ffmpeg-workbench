"""Running a tool's settings on files without a person: which files of a folder,
what the results are called, when a file copied into a watched folder is ready,
what ``--job`` works on (core/automation.py), and the queue job made from what
a tool would have queued (core/job_run.py) - plus ``--job`` run for real."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime

import pytest

from core import automation as auto
from core import job_run
from core.ops import chain

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ── which files ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("text", "has", "lacks"),
    [
        ("video", {".mp4", ".mkv", ".mov"}, {".mp3", ".png"}),
        ("Video, AUDIO", {".mp4", ".mp3", ".flac"}, {".png"}),
        ("pictures", {".png", ".jpg"}, {".mp4"}),
        ("mp4 .MOV; *.webm", {".mp4", ".mov", ".webm"}, {".mkv"}),
        ("media", {".mp4", ".wav"}, {".jpg"}),
    ],
)
def test_file_types_read_words_and_extensions(text, has, lacks):
    types = auto.parse_types(text)
    assert has <= types and not (lacks & types)


@pytest.mark.parametrize("text", ["", "  ,  ", "videos/../x", "not-an-ext!"])
def test_file_types_say_what_is_wrong(text):
    with pytest.raises(ValueError):
        auto.parse_types(text)


@pytest.mark.parametrize(
    ("name", "partial"),
    [
        ("clip.mp4", False),
        ("clip.part.mp4", True),  # ours, being written
        ("clip.mp4.part", True),  # Firefox
        ("clip.mp4.crdownload", True),  # Chrome
        ("clip.mp4.tmp", True),
        ("clip.mp4~", True),
        (".hidden.mp4", True),
        ("~$lock.mp4", True),
        ("my.party.mp4", False),
    ],
)
def test_partial_and_hidden_files_are_recognised(name, partial):
    assert auto.is_partial(name) is partial


def test_matching_files_skip_partials_results_and_done(tmp_path):
    for rel in (
        "b.mp4", "A.mov", "notes.txt", "c.part.mp4", ".h.mp4", "sub/d.mp4",
        "out/a_x.mp4", "done/old.mp4",
    ):  # fmt: skip
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes(b"x")
    types = auto.parse_types("video")
    skip = [str(tmp_path / "out"), str(tmp_path / "done")]
    flat = auto.matching_files(str(tmp_path), types, skip=skip)
    assert [os.path.basename(p) for p, _ in flat] == ["A.mov", "b.mp4"]
    deep = auto.matching_files(str(tmp_path), types, recursive=True, skip=skip)
    assert [(os.path.relpath(p, tmp_path), rel) for p, rel in deep] == [
        ("A.mov", ""),
        ("b.mp4", ""),
        (os.path.join("sub", "d.mp4"), "sub"),
    ]


# ── names ────────────────────────────────────────────────────────────────────


def test_result_names_follow_the_pattern():
    when = datetime(2026, 12, 7, 9, 5, 3)
    src = os.path.join("x", "Holiday clip.mov")
    assert (
        auto.result_stem(auto.DEFAULT_PATTERN, src, tool="Rotate & Flip")
        == "Holiday clip_rotate_flip"
    )
    stem = auto.result_stem("{n}-{name} {date} {time}", src, tool="t", n=7, now=when)
    assert stem == "007-Holiday clip 2026-12-07 09-05-03"
    assert auto.result_stem("{name}:<x>", src, tool="t") == "Holiday clip__x_"


@pytest.mark.parametrize("pattern", ["", "{nmae}_x", "{name", "sub/{name}", "a\\{name}"])
def test_bad_patterns_are_refused(pattern):
    with pytest.raises(ValueError):
        auto.check_pattern(pattern)


def test_slug_is_a_short_file_name_word():
    assert auto.slug("Rotate & Flip") == "rotate_flip"
    assert auto.slug("  ") == "edited"
    assert len(auto.slug("x" * 200)) == 40


def test_target_paths_are_free_and_never_the_source(tmp_path):
    src = tmp_path / "a.mp4"
    src.write_bytes(b"x")
    out = tmp_path / "out"
    out.mkdir()
    target = auto.Target(str(src), str(out), pattern="{name}")
    assert target.path(".mp4", "t") == str(out / "a.mp4")
    (out / "a.mp4").write_bytes(b"made")
    assert target.path(".mp4", "t") == str(out / "a (2).mp4")
    assert target.plain_path(".mp4", "t") == str(out / "a.mp4")
    taken = {os.path.normcase(str(out / "a (2).mp4"))}
    assert target.path(".mp4", "t", taken=taken) == str(out / "a (3).mp4")
    beside = auto.Target(str(src), "", pattern="{name}")  # next to it: never over it
    assert beside.path(".mp4", "t") == str(tmp_path / "a (2).mp4")
    assert beside.path(".gif", "t") == str(tmp_path / "a.gif")


@pytest.mark.parametrize(
    ("asked", "made", "got"),
    [
        (".mkv", ".mp4", ".mkv"),
        (".mp4", ".gif", ".gif"),
        (".wav", ".mp3", ".mp3"),
        ("", ".mp4", ".mp4"),
    ],
)
def test_a_named_result_keeps_its_extension_when_it_fits(asked, made, got):
    assert auto.keep_ext(asked, made) == got


# ── --job: what it works on ──────────────────────────────────────────────────


def test_plan_job_inputs_and_outputs(tmp_path):
    a, b = tmp_path / "a.mp4", tmp_path / "b.mp4"
    a.write_bytes(b"x")
    b.write_bytes(b"x")
    beside = auto.plan_job([str(a), str(b)], "")
    assert [(t.src, t.folder, t.n) for t in beside] == [(str(a), "", 1), (str(b), "", 2)]
    folder = auto.plan_job([str(a), str(b)], str(tmp_path / "new") + os.sep)
    assert {t.folder for t in folder} == {str(tmp_path / "new")}
    one = auto.plan_job([str(a)], str(tmp_path / "turned.mkv"))
    assert one[0].name == "turned.mkv" and one[0].folder == str(tmp_path)


@pytest.mark.parametrize(
    ("inputs", "output", "why"),
    [
        ([], "", "--input"),
        (["missing.mp4"], "", "no such file"),
        (["a.mp4", "b.mp4"], "one.mp4", "several"),
        (["a.mp4"], "a.mp4", "already exists"),
        (["a.mp4"], "nowhere/x.mp4", "doesn't exist"),
    ],
)
def test_plan_job_says_what_is_wrong(tmp_path, inputs, output, why):
    for n in ("a.mp4", "b.mp4"):
        (tmp_path / n).write_bytes(b"x")
    with pytest.raises(ValueError, match=why):
        auto.plan_job([str(tmp_path / i) for i in inputs], str(tmp_path / output) if output else "")


@pytest.mark.parametrize(
    ("argv", "code", "said"),
    [
        (["--input", "x.mp4"], 2, "go with --job"),
        (["--job", "no-such.ffwjob"], 1, "no-such.ffwjob"),
        (["--job", "{bad}"], 1, "not a job file"),
        (["--job", "{empty}"], 1, "--input"),
    ],
)
def test_job_arguments_are_checked_before_any_window(tmp_path, capsys, argv, code, said):
    import main

    bad = tmp_path / "bad.ffwjob"
    bad.write_text("{}")
    empty = tmp_path / "empty.ffwjob"
    empty.write_text(json.dumps({"kind": "ffmpeg-workbench-job", "tool": "rotate_flip"}))
    argv = [a.replace("{bad}", str(bad)).replace("{empty}", str(empty)) for a in argv]
    assert main.main(argv) == code
    assert said in capsys.readouterr().err


def test_a_jobs_own_files_are_left_out_of_its_settings(tmp_path):
    video, out, lut = str(tmp_path / "v.mp4"), str(tmp_path / "v_out.mp4"), str(tmp_path / "x.cube")
    settings = {"vars": {"src": video, "save": out, "lut": lut, "rot": 90}, "extra": {"k": 1}}
    kept = auto.job_settings(settings, [video, out])
    assert kept == {"vars": {"lut": lut, "rot": 90}, "extra": {"k": 1}}


# ── watching ─────────────────────────────────────────────────────────────────


def test_a_file_is_ready_once_it_stops_growing():
    w = auto.Watcher(settle=3.0)
    w.start({"/w/old.mp4": (10, 1.0)}, include_existing=False)
    assert w.update({"/w/old.mp4": (10, 1.0), "/w/new.mp4": (100, 5.0)}, now=0.0) == []
    assert w.waiting() == 1
    assert w.update({"/w/old.mp4": (10, 1.0), "/w/new.mp4": (900, 6.0)}, now=2.0) == []  # growing
    assert w.update({"/w/new.mp4": (900, 6.0)}, now=4.0) == []  # same size, only 2 s
    assert w.update({"/w/new.mp4": (900, 6.0)}, now=5.0) == ["/w/new.mp4"]
    assert w.update({"/w/new.mp4": (900, 6.0)}, now=60.0) == []  # handed out once
    assert w.waiting() == 0


def test_empty_files_wait_and_replaced_files_come_again():
    w = auto.Watcher(settle=1.0)
    w.start({}, include_existing=True)
    assert w.update({"/w/a.mp4": (0, 1.0)}, now=0.0) == []
    assert w.update({"/w/a.mp4": (0, 1.0)}, now=10.0) == []  # nothing in it yet
    w.update({"/w/a.mp4": (5, 2.0)}, now=11.0)
    assert w.update({"/w/a.mp4": (5, 2.0)}, now=12.0) == ["/w/a.mp4"]
    w.update({}, now=13.0)  # moved to "done"
    w.update({"/w/a.mp4": (7, 3.0)}, now=14.0)  # a new file of the same name
    assert w.update({"/w/a.mp4": (7, 3.0)}, now=15.5) == ["/w/a.mp4"]


def test_existing_files_and_results_are_left_alone():
    w = auto.Watcher(settle=0.0)
    w.start({"/w/there.mp4": (5, 1.0)}, include_existing=True)
    w.made("/w/there_rotate_flip.mp4")
    files = {"/w/there.mp4": (5, 1.0), "/w/there_rotate_flip.mp4": (9, 2.0)}
    w.update(files, now=0.0)
    assert w.update(files, now=1.0) == ["/w/there.mp4"]
    w.start({"/w/there.mp4": (5, 1.0)}, include_existing=False)
    w.update(files, now=0.0)
    assert w.update(files, now=1.0) == ["/w/there_rotate_flip.mp4"]  # not made by this watch


def test_listing_and_moving_to_done(tmp_path):
    (tmp_path / "a.mp4").write_bytes(b"abc")
    (tmp_path / "b.part.mp4").write_bytes(b"abc")
    found = auto.listing(str(tmp_path), auto.parse_types("video"))
    assert list(found) == [str(tmp_path / "a.mp4")] and found[str(tmp_path / "a.mp4")][0] == 3
    moved = auto.move_to_done(str(tmp_path / "a.mp4"))
    assert moved == str(tmp_path / "done" / "a.mp4") and os.path.isfile(moved)
    (tmp_path / "a.mp4").write_bytes(b"again")
    assert auto.move_to_done(str(tmp_path / "a.mp4")) == str(tmp_path / "done" / "a (2).mp4")


def test_results_saved_where_it_watches_are_still_looked_at(tmp_path):
    w, done = str(tmp_path / "w"), str(tmp_path / "w" / "done")
    assert auto.watch_skips(w, w) == (done,)
    assert auto.watch_skips(w, str(tmp_path)) == (done,)  # a folder above it
    assert auto.watch_skips(w, str(tmp_path / "w" / "out")) == (done, str(tmp_path / "w" / "out"))


def test_check_folders(tmp_path):
    with pytest.raises(ValueError, match="folder to watch"):
        auto.check_folders(str(tmp_path / "nope"), str(tmp_path))
    with pytest.raises(ValueError, match="results go"):
        auto.check_folders(str(tmp_path), "")
    (tmp_path / "f").write_bytes(b"")
    with pytest.raises(ValueError, match="is a file"):
        auto.check_folders(str(tmp_path), str(tmp_path / "f"))
    auto.check_folders(str(tmp_path), str(tmp_path / "new"))


# ── the queue job made from a capture ────────────────────────────────────────


def test_captured_commands_are_pointed_at_the_result():
    cap = job_run.Captured.of(
        "/v/in.mp4", "/tmp/w/s-out.mp4",
        [["/bin/ffmpeg", "-i", "/v/in.mp4", "-vf", "hflip", "/tmp/w/s-out.mp4"]], None,
    )  # fmt: skip
    assert cap.cmds == (("/bin/ffmpeg", "-i", chain.IN, "-vf", "hflip", chain.OUT),)
    assert cap.ext == ".mp4" and not cap.is_python
    cmds = job_run.commands_for(cap, "/v/other.mov", "/r/other.part.mp4")
    assert cmds == [
        ["/bin/ffmpeg", "-y", "-i", "/v/other.mov", "-vf", "hflip", "/r/other.part.mp4"]
    ]
    p = job_run.one_pass(cap, "/v/other.mov", "/r/x.mp4")
    assert p.own_format and p.final and p.run is None and p.writes == "/r/x.mp4"


def test_a_python_job_is_kept_with_where_it_meant_to_write():
    def tool_job(_log, _cancelled, _ctx):
        return 0

    cap = job_run.Captured.of("/v/in.mp4", "/tmp/w/s-out.gif", None, tool_job)
    assert cap.is_python and cap.ext == ".gif"
    p = job_run.one_pass(cap, "/v/in.mp4", "/r/x.gif")
    assert p.run is tool_job and p.made == "/tmp/w/s-out.gif" and p.own_format


def test_a_job_never_writes_over_its_source():
    cap = job_run.Captured.of(
        "/v/in.mp4", "/w/o.mp4", [["ffmpeg", "-i", "/v/in.mp4", "/w/o.mp4"]], None
    )
    with pytest.raises(ValueError):
        job_run.work(cap, "/v/in.mp4", "/v/in.mp4")


# ── --job, for real ──────────────────────────────────────────────────────────


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_job_file_runs_from_the_command_line(media, tmp_path):
    """A Rotate & Flip job file run with --job on a tiny clip: progress on stderr,
    the result's path on stdout, exit code 0 - and the picture really turned."""
    from core import ffmpeg as ff
    from core import user_presets as up
    from tests.gui_harness import ensure_display

    ensure_display()
    job = up.Job(
        tool="rotate_flip", settings={"vars": {"lossless_var": 0, "rot_var": 90}, "extra": {}}
    )
    job_path = tmp_path / "turn.ffwjob"
    up.write_job(job, str(job_path))
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(open(media["h264"], "rb").read())
    out_dir = tmp_path / "results"
    env = dict(os.environ)
    for key, sub in (("CONFIG", "cfg"), ("DATA", "data"), ("CACHE", "cache"), ("LOG", "logs")):
        env[f"CROSSFADER_{key}_DIR"] = str(tmp_path / sub)
    res = subprocess.run(
        [sys.executable, os.path.join(ROOT, "main.py"), "--job", str(job_path),
         "--input", str(clip), "--output", str(out_dir) + os.sep],
        capture_output=True, text=True, timeout=300, env=env, check=False,
    )  # fmt: skip
    assert res.returncode == 0, res.stderr[-2000:]
    made = res.stdout.strip().splitlines()[-1]
    assert made == str(out_dir / "clip_rotate_flip.mp4")
    assert "progress 100%" in res.stderr
    before, after = ff.probe(str(clip)), ff.probe(made, use_cache=False)
    assert (after.width, after.height) == (before.height, before.width)
    assert not [n for n in os.listdir(out_dir) if ".part" in n]


@pytest.mark.gui
def test_job_for_a_tool_that_cannot_run_says_so(tmp_path, media):
    from core import user_presets as up
    from tests.gui_harness import ensure_display

    ensure_display()
    job_path = tmp_path / "join.ffwjob"
    up.write_job(up.Job(tool="batch_joiner", settings={}, inputs=[media["h264"]]), str(job_path))
    env = dict(os.environ, CROSSFADER_CONFIG_DIR=str(tmp_path / "cfg"),
               CROSSFADER_DATA_DIR=str(tmp_path / "d"), CROSSFADER_CACHE_DIR=str(tmp_path / "c"),
               CROSSFADER_LOG_DIR=str(tmp_path / "l"))  # fmt: skip
    res = subprocess.run(
        [sys.executable, os.path.join(ROOT, "main.py"), "--job", str(job_path), "--output", str(tmp_path)],
        capture_output=True, text=True, timeout=120, env=env, check=False,
    )  # fmt: skip
    assert res.returncode == 1
    assert "can't run from a job file" in res.stderr
