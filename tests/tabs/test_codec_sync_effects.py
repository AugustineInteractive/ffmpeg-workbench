"""Codec Cruncher, Audio Sync Shifter and every Special Effect, rendered for real
(these tools had no render tests - Codec Cruncher didn't even open)."""

import os
import re

import pytest

from core import ffmpeg as ff
from core.ops import codec as co

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _ok(ui):
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    assert not ui.dialogs.warnings(), ui.dialogs.warnings()


# ── Codec Cruncher ───────────────────────────────────────────────────────────


def _cruncher(
    ui, src, out, *, codec, container="auto", audio="aac256", copy_video=False, ten_bit=False
):
    ui.reset()
    tab = ui.open("Codec Cruncher")
    tab.src_row.set(src)
    tab._source_changed(src)
    tab.copy_video.set(copy_video)
    tab.encoder.set_codec(codec)
    tab.encoder._ten_bit.set(ten_bit)
    tab.container_var.set(container)
    tab.audio_var.set(co.AUDIO[audio].label)
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(300)
    _ok(ui)
    return ff.probe(out, use_cache=False)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_cruncher_reencodes(ui, media, outdir):
    info = _cruncher(
        ui, media["h264"], str(outdir / "c.mkv"), codec="hevc", container="mkv", audio="opus"
    )
    assert (info.require_video().codec, info.require_audio().codec) == ("hevc", "opus")
    assert info.duration == pytest.approx(6.0, abs=0.1)
    info = _cruncher(ui, media["h264_b"], str(outdir / "p.mov"), codec="prores", audio="pcm24")
    assert (info.require_video().codec, info.require_audio().codec) == ("prores", "pcm_s24le")


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_cruncher_copies_video(ui, media, outdir):
    info = _cruncher(
        ui,
        media["vp9"],
        str(outdir / "v.mkv"),
        codec="h264",
        container="mkv",
        audio="copy",
        copy_video=True,
    )
    assert (info.require_video().codec, info.require_audio().codec) == ("vp9", "opus")


def test_cruncher_sample_maths():
    assert co.sample_window(600) == (295.0, 10.0)  # from the middle
    assert co.sample_window(12) == (0.0, 12)  # a short video: all of it
    est = co.estimate(1_000_000, 10, 600, 4.0)
    assert (est.size_bytes, est.kbps, est.encode_seconds) == (60_000_000, 800, 240.0)


@pytest.mark.ffmpeg
def test_cruncher_test_piece_is_only_that_piece(media, tmp_path):
    import subprocess

    from core import encoders as enc

    info = ff.probe(media["h264"])
    out = str(tmp_path / "piece.mp4")
    venc = enc.video("h264", "high", hw="off", container="mp4")
    cmd, _notes = co.crunch_cmd(
        media["h264"], out, info, venc, "aac192", "mp4", keep_all=True, window=(2.0, 1.5)
    )
    assert cmd.index("-ss") < cmd.index("-i")
    subprocess.run(cmd, check=True, capture_output=True, timeout=120)
    assert ff.probe(out, use_cache=False).duration == pytest.approx(1.5, abs=0.1)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_cruncher_test_encode_predicts_the_size(ui, media, outdir):
    ui.reset()
    tab = ui.open("Codec Cruncher")
    tab.src_row.set(media["h264"])
    tab._source_changed(media["h264"])
    tab.copy_video.set(False)
    tab.encoder.set_codec("h264")
    tab.encoder._ten_bit.set(False)
    tab.container_var.set("auto")
    tab.audio_var.set(co.AUDIO["aac192"].label)
    out = outdir / "full.mp4"
    tab.out_row.set(str(out))
    tab._sample()
    ui.wait_idle(300)
    _ok(ui)
    assert not [d for d in ui.dialogs.log if d[0] == "showinfo"]  # the answer is on the page
    text = tab.sample_lbl.cget("text")
    assert "whole video will be about" in text and "original" in text, text
    assert os.listdir(outdir) == []  # the test piece leaves nothing behind
    sizes = re.search(r"about ([\d.]+) (KB|MB)", text)
    assert sizes
    guess = float(sizes.group(1)) * (1024 if sizes.group(2) == "KB" else 1024 * 1024)
    tab._render()
    ui.wait_idle(300)
    _ok(ui)
    assert guess == pytest.approx(os.path.getsize(out), rel=0.1)  # a short video: all of it


# ── Audio Sync Shifter ───────────────────────────────────────────────────────


@pytest.mark.gui
@pytest.mark.ffmpeg
@pytest.mark.parametrize("offset,lossless", [(0.5, True), (-0.3, False), (0.25, False)])
def test_sync_shifter(ui, media, outdir, offset, lossless):
    ui.reset()
    tab = ui.open("Audio Sync Shifter")
    tab.src_row.set(media["h264"])
    tab._source_changed(media["h264"])
    ui.pump(0.2)
    tab.offset_var.set(f"{offset:.3f}")
    tab.lossless_var.set(lossless)
    if hasattr(tab, "drift_var"):
        tab.drift_var.set("0")  # no drift fix: a plain shift
    out = str(outdir / f"sync_{offset}_{lossless}.mkv")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    _ok(ui)
    info = ff.probe(out, use_cache=False)
    if lossless:
        # the sound's timestamps start later; nothing re-encoded
        assert info.require_audio().start_time - info.require_video().start_time == pytest.approx(
            offset, abs=0.05
        )
        assert info.require_audio().codec == ff.probe(media["h264"]).require_audio().codec
    elif offset > 0:
        assert _mean_db(out, 0.0, offset - 0.05) < -60  # silence in front...
        assert _mean_db(out, 1.0, 1.0) > -30  # ...then the sound
    else:
        assert (
            _mean_db(out, 6.0 + offset + 0.05, -offset - 0.1) < -60
        )  # starts earlier: silence at the end
        assert _mean_db(out, 1.0, 1.0) > -30


def _mean_db(path, start, dur):
    r = ff.capture(
        [
            ff.ffmpeg_path(),
            "-hide_banner",
            "-nostdin",
            "-ss",
            f"{start:.3f}",
            "-t",
            f"{dur:.3f}",
            "-i",
            path,
            "-map",
            "0:a:0",
            "-af",
            "volumedetect",
            "-f",
            "null",
            "-",
        ],
        timeout=60,
    )
    m = re.search(r"mean_volume:\s*(-?[\d.]+|-inf)", r.stderr or "")
    return float(m.group(1)) if m and m.group(1) != "-inf" else -200.0


# ── Special Effects: every effect ────────────────────────────────────────────


def _effects():
    """Every effect of the page, by where it lives on it ("intros.fade_in"): the
    ones whose source a Builder recipe saves (RECIPE_KEYS, one name per effect)."""
    from tabs.visuals.effects.tab import SpecialEffectsTab

    return sorted(
        path.removesuffix(".src")
        for path, old in SpecialEffectsTab.RECIPE_KEYS.items()
        if path.endswith(".src") and old.endswith("_src")
    )


def _part(tab, path):
    obj = tab
    for name in path.split("."):
        obj = getattr(obj, name)
    return obj


EFFECTS = _effects()


def test_found_every_effect():
    assert len(EFFECTS) >= 25


@pytest.mark.gui
@pytest.mark.ffmpeg
@pytest.mark.parametrize("path", EFFECTS)
@pytest.mark.parametrize("source", ["h264", "vertical_noaudio"])
def test_every_effect_renders(ui, media, outdir, path, source):
    ui.reset()
    tab = ui.open("Special Effects")
    effect = _part(tab, path)
    out = str(outdir / f"{path}.mp4")
    effect.src.set(media[source])
    effect.out.set(out)
    effect.render()
    ui.wait_idle(240)
    _ok(ui)
    info = ff.probe(out, use_cache=False)
    src = ff.probe(media[source])
    assert info.require_video().width % 2 == 0 and info.require_video().pix_fmt == "yuv420p"
    assert info.duration >= src.duration - 0.2
    assert info.has_audio == src.has_audio
