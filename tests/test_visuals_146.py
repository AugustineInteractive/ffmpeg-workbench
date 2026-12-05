"""1.4.6 additions to the first group of visual tools, engine side: what each
new setting means, and real renders that show it does what it says."""

from __future__ import annotations

import re
import subprocess

import pytest

from core import ffmpeg as ff
from core.ops import media_gen as mg


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300, check=False)
    assert r.returncode == 0, r.stderr[-800:]
    return r


# ── Media Generator: sync test and timecode burn-in ──────────────────────────


def test_burn_in_uses_drop_frame_only_at_ntsc_rates():
    assert "00\\\\:00\\\\:00\\;00" in mg.burn_in("30000/1001", 1080)
    assert "00\\\\:00\\\\:00\\;00" in mg.burn_in("60000/1001", 1080)
    for rate in ("25", "24000/1001", "50"):
        assert "00\\\\:00\\\\:00\\\\:00" in mg.burn_in(rate, 1080)
    assert "%{frame_num}" in mg.burn_in("25", 720)


def test_timecode_is_only_added_when_asked():
    plain, _dur, _tf = mg.generate_cmd(
        mg.Generate(pattern="testsrc", audio="none", seconds=2), "a.mp4"
    )
    burnt, _dur, _tf = mg.generate_cmd(
        mg.Generate(pattern="testsrc", audio="none", seconds=2, timecode=True), "a.mp4"
    )
    assert "timecode=" not in " ".join(plain)
    assert "timecode_rate=25" in " ".join(burnt)


def _flashes_and_beeps(path: str) -> tuple[list[float], list[float]]:
    """When the picture turns white, and when the sound starts."""
    r = _run(
        [
            ff.ffmpeg_path(),
            "-hide_banner",
            "-i",
            path,
            "-vf",
            "signalstats,metadata=print:key=lavfi.signalstats.YAVG",
            "-af",
            "silencedetect=n=-40dB:d=0.001",
            "-f",
            "null",
            "-",
        ]
    )
    flashes: list[float] = []
    now = 0.0
    for line in r.stderr.splitlines():
        if m := re.search(r"pts_time:([\d.]+)", line):
            now = float(m.group(1))
        if (m := re.search(r"YAVG=([\d.]+)", line)) and float(m.group(1)) > 150:
            flashes.append(now)
    # sound starts at 0 and at the end of every silence
    beeps = [0.0, *(float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr))]
    return flashes, [b for b in beeps if b < 2.9]


@pytest.mark.ffmpeg
@pytest.mark.parametrize("rate", ["25", "30000/1001", "24000/1001"])
def test_sync_test_flash_and_beep_start_together(tmp_path, rate):
    out = str(tmp_path / "sync.mp4")
    cmd, _dur, _tf = mg.generate_cmd(
        mg.Generate(
            pattern="sync",
            audio="beeps",
            seconds=3,
            width=320,
            height=180,
            rate=rate,
            timecode=True,
        ),
        out,
    )
    _run(cmd)
    flashes, beeps = _flashes_and_beeps(out)
    assert len(flashes) == 3  # one white frame a second, no more
    assert beeps == pytest.approx(flashes, abs=0.002)


# ── Special Effects: speed lines ─────────────────────────────────────────────


def _rgb_frame(vf: str, w: int = 320, h: int = 180, colour: str = "808080") -> bytes:
    """One frame of a plain colour with *vf* on it, as raw RGB."""
    r = subprocess.run(
        [
            ff.ffmpeg_path(),
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"color=c=0x{colour}:size={w}x{h}:rate=25:duration=1",
            "-vf",
            vf,
            "-frames:v",
            "1",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ],
        capture_output=True,
        timeout=120,
        check=False,
    )
    assert r.returncode == 0, r.stderr[-800:]
    assert len(r.stdout) == w * h * 3
    return r.stdout


@pytest.mark.ffmpeg
def test_speed_lines_rush_in_from_the_edges_and_leave_the_middle_clear():
    from core.ops import fxlab

    effect = fxlab.BY_ID["speed_lines"]
    vf = fxlab.chain(effect, {"colour": "#ff0000", "amount": 1.0, "clear": 0.5}, 320, 180)
    px = _rgb_frame(vf)

    def red(x: int, y: int) -> bool:
        r, g, b = px[(y * 320 + x) * 3 : (y * 320 + x) * 3 + 3]
        return r > 200 and g < 60 and b < 60

    middle = [red(x, y) for x in range(130, 190) for y in range(70, 110)]
    border = [red(x, y) for x in range(320) for y in (0, 1, 178, 179)]
    assert not any(middle)  # the middle stays clear
    assert 0.2 < sum(border) / len(border) < 0.95  # lines, with gaps between them
