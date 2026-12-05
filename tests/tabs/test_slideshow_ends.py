"""Slideshow Maker: "fade in and out" at the start and end of the show."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core import proc

pytestmark = [pytest.mark.gui, pytest.mark.ffmpeg]


def _brightness(path: str, at: float) -> float:
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-ss", f"{at:.3f}", "-i", path, "-frames:v", "1"]
    vf = "signalstats,metadata=print:key=lavfi.signalstats.YAVG"
    res = proc.run([*cmd, "-vf", vf, "-f", "null", "-"], timeout=60, merge_stderr=True)
    line = next(x for x in res.stdout.splitlines() if "YAVG=" in x)
    return float(line.rsplit("=", 1)[1])


def test_the_show_fades_in_from_black_and_out_at_the_end(ui, media, outdir):
    ui.reset()
    tab = ui.open("Slideshow Maker")
    tab._clear()
    assert tab.add_paths([media["png"], media["png"]]) == 2
    tab._show.seconds.set("2")
    tab._show.trans_seconds.set("0.5")
    assert not tab._show.fade_ends.get()  # off unless asked for
    tab._show.fade_ends.set(True)
    out = str(outdir / "faded_show.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(300)
    assert not ui.dialogs.errors() and not ui.dialogs.warnings()
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(3.5, abs=0.2)
    assert _brightness(out, 0.0) < 20
    assert _brightness(out, 1.75) > 40
    assert _brightness(out, info.duration - 0.05) < 25
