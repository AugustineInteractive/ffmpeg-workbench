"""1.4.6 additions to Green Screen, Denoise, Deinterlace, Sharpen, Picture-in-Picture,
Privacy Blur, Text Blurrer, Animated Zoom and Transition Studio: what their new
settings mean (core/ops), with real FFmpeg where it matters."""

import subprocess

import pytest

from core import ffmpeg as ff
from core.ops import green_key as gk


def _raw(cmd_tail, path, at=1.0):
    """Bytes of one frame of *path* at *at* s after the filter graph *cmd_tail*."""
    r = subprocess.run(
        [ff.ffmpeg_path(), "-v", "error", "-ss", str(at), "-i", path, "-frames:v", "1",
         "-filter_complex", cmd_tail, "-f", "rawvideo", "-"],
        capture_output=True, check=True,
    )  # fmt: skip
    return r.stdout


# ── Green Screen Keyer: the matte's edge ─────────────────────────────────────


def test_edge_chain_unchanged_by_default():
    keyer = gk.key_chain("chroma", "00B140", 0.1, 0.1, True)
    assert gk.edge_chain(keyer) == keyer
    assert gk.edge_chain(keyer, 0, 0.01) == keyer


def test_edge_chain_shrinks_and_softens():
    keyer = gk.key_chain("color", "FF0000", 0.1, 0.1, False)
    g = gk.edge_chain(keyer, 3, 1.5)
    assert g.startswith(keyer + ",split[gkm0][gkm1]")
    assert g.count("erosion") == 3 and "gblur=sigma=1.50" in g and g.endswith("alphamerge")
    assert gk.edge_chain(keyer, 99).count("erosion") == gk.MAX_SHRINK


@pytest.mark.ffmpeg
def test_edge_chain_trims_the_outline(media):
    """The plate's subject starts at x=440: shrunk by 3 px, the first columns go clear."""
    keyer = gk.key_chain("chroma", "00FF00", 0.12, 0.08, True)

    def alpha_row(chain):
        return list(_raw(f"[0:v]{chain},alphaextract,crop=8:1:438:300", media["greenscreen"]))

    plain, shrunk, soft = (
        alpha_row(keyer),
        alpha_row(gk.edge_chain(keyer, 3)),
        alpha_row(gk.edge_chain(keyer, 0, 2.0)),
    )
    assert plain[2] > 200 and shrunk[2] == 0 and shrunk[-1] > 200
    assert 0 < soft[1] < 255 and 0 < soft[2] < 255  # feathered: neither clear nor solid


# ── Denoise: compression clean-ups ───────────────────────────────────────────


def test_cleanup_goes_round_the_denoiser():
    from core.ops import denoise as dn

    chain = dn.denoise_chain("fast", 5)
    assert dn.with_cleanup(chain) == chain
    both = dn.with_cleanup(chain, deblock=True, deband=True)
    assert both == f"{dn.DEBLOCK},{chain},{dn.DEBAND}"
    gpu = dn.denoise_chain("nlm", 5, gpu=True)
    assert dn.with_cleanup(gpu, deband=True).endswith("hwdownload,format=yuv420p," + dn.DEBAND)


@pytest.mark.ffmpeg
def test_cleanups_change_a_blocky_banded_picture():
    """8x8 blocks get their edges smoothed; a stepped gradient gets its steps dithered."""
    from core.ops import denoise as dn

    blocky = "testsrc2=s=320x184:d=1,scale=40:23,scale=320:184:flags=neighbor,format=yuv420p"
    steps = (
        "gradients=s=320x184:d=1:c0=0x203040:c1=0x405060,lutyuv=y=bitand(val\\,240),format=yuv420p"
    )

    def frame(src, chain):
        r = subprocess.run(
            [ff.ffmpeg_path(), "-v", "error", "-f", "lavfi", "-i", src, "-frames:v", "1",
             "-vf", chain, "-f", "rawvideo", "-"],
            capture_output=True, check=True,
        )  # fmt: skip
        return r.stdout

    assert frame(blocky, dn.with_cleanup("null", deblock=True)) != frame(blocky, "null")
    assert frame(steps, dn.with_cleanup("null", deband=True)) != frame(steps, "null")
