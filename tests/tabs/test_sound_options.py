"""The sound options on the pages that re-encode films: the Codec Cruncher and the
Format Converter keep 5.1 or mix it down, and pass DTS / TrueHD through."""

from __future__ import annotations

import os
import subprocess

import pytest

from core import ffmpeg as ff
from core.audio_keep import Surround

pytestmark = [pytest.mark.gui, pytest.mark.ffmpeg]


@pytest.fixture(scope="module")
def dts_film(tmp_path_factory) -> str:
    """A second of picture with 5.1 DTS sound, in an MKV."""
    path = str(tmp_path_factory.mktemp("film") / "film.mkv")
    subprocess.run(
        [
            ff.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=s=160x90:r=10:d=1",
            "-f", "lavfi", "-i", "sine=440:d=1,aformat=channel_layouts=5.1(side)",
            "-c:v", "libvpx-vp9", "-deadline", "realtime", "-cpu-used", "8",
            "-c:a", "dca", "-strict", "-2", path,
        ],
        check=True,
    )  # fmt: skip
    return path


def _ok(ui):
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    assert not ui.dialogs.warnings(), ui.dialogs.warnings()


def test_codec_cruncher_passes_dts_through(ui, dts_film, outdir):
    ui.reset()
    tab = ui.open("Codec Cruncher")
    tab.src_row.set(dts_film)
    tab._source_changed(dts_film)
    assert "5.1 DTS" in tab.sound.found.cget("text")  # the page says what the file has
    tab.copy_video.set(True)
    tab.container_var.set("mkv")
    tab.sound.passthrough.set(True)
    out = str(outdir / "passed.mkv")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(120)
    _ok(ui)
    sound = ff.probe(out, use_cache=False).require_audio()
    assert (sound.codec, sound.channels) == ("dts", 6)


def test_codec_cruncher_mixes_down_to_pro_logic(ui, dts_film, outdir):
    ui.reset()
    tab = ui.open("Codec Cruncher")
    tab.src_row.set(dts_film)
    tab._source_changed(dts_film)
    tab.copy_video.set(True)
    tab.container_var.set("mkv")
    tab.sound.surround.value = Surround.PROLOGIC
    out = str(outdir / "pl2.mkv")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(120)
    _ok(ui)
    sound = ff.probe(out, use_cache=False).require_audio()
    assert (sound.codec, sound.channels) == ("aac", 2)


def test_format_converter_mixes_down_to_stereo(ui, dts_film, outdir):
    ui.reset()
    tab = ui.open("Format Converter")
    tab._clear()
    tab.load_file(dts_film)
    from tabs.transcoder.converter import FORMATS

    tab.fmt_var.set(FORMATS["mp4"][0])
    tab.sound.surround.value = Surround.STEREO
    tab.out_dir_var.set(str(outdir))
    tab._render()
    ui.wait_idle(120)
    _ok(ui)
    out = [f for f in os.listdir(outdir) if f.endswith(".mp4")]
    sound = ff.probe(str(outdir / out[0]), use_cache=False).require_audio()
    assert (sound.codec, sound.channels) == ("aac", 2)
