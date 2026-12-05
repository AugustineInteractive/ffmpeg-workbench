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


# ── Deinterlace: checking whether the video really is interlaced ─────────────

_IDET_LOG = """
[Parsed_idet_0 @ 0x1] Repeated Fields: Neither:     0 Top:     0 Bottom:     0
[Parsed_idet_0 @ 0x1] Multi frame detection: TFF:     0 BFF:     0 Progressive:     0 Undetermined:     0
[Parsed_idet_0 @ 0x2] Repeated Fields: Neither:    72 Top:    24 Bottom:    24
[Parsed_idet_0 @ 0x2] Single frame detection: TFF:   105 BFF:     9 Progressive:     6 Undetermined:     0
[Parsed_idet_0 @ 0x2] Multi frame detection: TFF:   120 BFF:     0 Progressive:     0 Undetermined:     0
"""


def test_parse_idet_reads_the_last_report():
    from core.ops.deinterlace import FieldScan, parse_idet

    assert parse_idet(_IDET_LOG) == FieldScan(120, 0, 0, 0, 48, 120)
    assert parse_idet("no report here") == FieldScan()


@pytest.mark.parametrize(
    "counts,verdict,advice",
    [
        ((120, 0, 0, 0, 48, 120), "telecine", ("ivtc", "auto")),
        ((100, 2, 5, 0, 0, 107), "interlaced", ("smart", "tff")),
        ((3, 90, 10, 0, 0, 103), "interlaced", ("smart", "bff")),
        ((2, 1, 97, 20, 0, 120), "progressive", None),
        ((56, 48, 16, 0, 0, 120), "mixed", ("smart", "auto")),  # comb-like, but no one order
        ((0, 0, 0, 120, 0, 120), "unknown", None),
    ],
)
def test_field_scan_advice(counts, verdict, advice):
    from core.ops.deinterlace import FieldScan

    scan = FieldScan(*counts)
    assert scan.verdict == verdict and scan.advice() == advice


@pytest.mark.ffmpeg
@pytest.mark.parametrize(
    "made,verdict",
    [
        ("testsrc=s=640x360:r=30:d=4", "progressive"),
        ("testsrc2=s=720x576:r=50:d=4,tinterlace=4,setfield=tff", "interlaced"),
        ("testsrc2=s=720x480:r=24000/1001:d=4,telecine=pattern=23", "telecine"),
    ],
)
def test_scan_fields_tells_them_apart(tmp_path, made, verdict):
    from core.ops.deinterlace import scan_fields

    path = str(tmp_path / "clip.mp4")
    subprocess.run(
        [ff.ffmpeg_path(), "-y", "-v", "error", "-f", "lavfi", "-i", made,
         "-c:v", "libx264", "-pix_fmt", "yuv420p", path],
        check=True,
    )  # fmt: skip
    scan = scan_fields(path, 4.0)
    assert scan.verdict == verdict, scan
    assert scan.looked_at >= 90


# ── Sharpen: edges only ──────────────────────────────────────────────────────


def test_edges_only_wraps_the_chain():
    from core.ops import sharpen as sh

    chain = sh.sharpen_chain("cas", 0.5)
    assert sh.edges_only(chain, False) == chain
    g = sh.edges_only(chain, True)
    assert f"[shb]{chain}[shs]" in g and g.endswith("maskedmerge=planes=1")


@pytest.mark.ffmpeg
@pytest.mark.parametrize("method", ["cas", "unsharp"])
def test_edges_only_leaves_the_grain_alone(method):
    """Flat grey with moving grain: sharpened all over the grain grows, edges only it
    doesn't; a test card's edges still change."""
    import statistics

    from core.ops import sharpen as sh

    noisy = "color=c=gray:s=320x240:r=25:d=1,noise=alls=12:allf=t,format=yuv420p"
    card = "testsrc=s=320x240:r=25:d=1,format=yuv420p"

    def frame(src, chain):
        r = subprocess.run(
            [ff.ffmpeg_path(), "-v", "error", "-f", "lavfi", "-i", src, "-vf",
             f"{chain},trim=start_frame=5,format=gray", "-frames:v", "1", "-f", "rawvideo", "-"],
            capture_output=True, check=True,
        )  # fmt: skip
        return r.stdout

    chain = sh.sharpen_chain(method, 0.6)
    grain = statistics.pstdev(frame(noisy, "null"))
    assert statistics.pstdev(frame(noisy, chain)) > grain * 1.4
    assert statistics.pstdev(frame(noisy, sh.edges_only(chain, True))) < grain * 1.05
    assert frame(card, sh.edges_only(chain, True)) != frame(card, "null")


# ── Picture-in-Picture: cropping the inset ───────────────────────────────────


def test_pip_crop_changes_the_inset_shape():
    from core.ops.pip import PipSpec, pip_graph

    plain = PipSpec((1920, 1080), (1280, 720), pct=25)
    assert plain.crop_filter() == "" and "crop=" not in pip_graph(plain)
    side = PipSpec((1920, 1080), (1280, 720), pct=25, crop=(25, 0, 25, 0))
    assert side.shown_size() == (640, 720)
    assert side.inset_size() == (480, 540)  # half as wide, so twice as tall for its width
    g = pip_graph(side)
    assert "crop=w=iw*0.5000:h=ih*1.0000:x=iw*0.2500:y=ih*0.0000,scale=480:540" in g
    with pytest.raises(ValueError):
        PipSpec((1920, 1080), (1280, 720), crop=(50, 0, 50, 0)).crop_filter()


@pytest.mark.ffmpeg
def test_pip_crop_cuts_off_the_inset_edge():
    """An inset red on the left, blue on its right 45%: cropped 45% from the right, the
    inset is all red."""
    from core.ops.pip import PipSpec, pip_graph

    inset = "color=c=red:s=320x180:d=1,drawbox=x=176:y=0:w=144:h=180:color=blue:t=fill"
    bg = "color=c=black:s=640x360:d=1"

    def pixel(spec, x, y):
        r = subprocess.run(
            [ff.ffmpeg_path(), "-v", "error", "-f", "lavfi", "-i", bg, "-f", "lavfi", "-i", inset,
             "-filter_complex", pip_graph(spec) + f";[v]crop=2:2:{x}:{y},format=rgb24[o]",
             "-map", "[o]", "-frames:v", "1", "-f", "rawvideo", "-"],
            capture_output=True, check=True,
        )  # fmt: skip
        return r.stdout[:3]

    spec = PipSpec((640, 360), (320, 180), pct=50, place="c", margin_pct=0)
    x, y = spec.target_xy()
    w, h = spec.inset_size()
    at = (x + w * 3 // 4, y + h // 2)  # three quarters across the inset
    assert pixel(spec, *at)[2] > 200  # blue there
    cropped = PipSpec((640, 360), (320, 180), pct=50, place="c", margin_pct=0, crop=(0, 0, 45, 0))
    x, y = cropped.target_xy()
    w, h = cropped.inset_size()
    r, _g, b = pixel(cropped, x + w * 3 // 4, y + h // 2)
    assert r > 200 and b < 60


# ── Privacy Blur: oval regions ───────────────────────────────────────────────


def test_oval_regions_in_the_graph():
    import dataclasses

    from core.ops.region_blur import Region, blur_graph

    oval = Region(0.1, 0.1, 0.2, 0.3, "blur", shape="oval")
    g = blur_graph([oval, Region(0.5, 0.5, 0.2, 0.2, "box", shape="oval")], 1280, 720)
    assert g.count("geq=") == 2 and "split=3[base][c0][c1]" in g
    assert "drawbox=x=0:y=0:w=iw:h=ih" in g  # the oval box is cut out and shaped, not drawn on
    plain = blur_graph([Region(0.1, 0.1, 0.2, 0.3, "blur")], 1280, 720)
    assert "geq" not in plain
    assert "⬭" in oval.label() and "⬭" not in Region(0, 0, 1, 1).label()
    old = {k: v for k, v in dataclasses.asdict(oval).items() if k != "shape"}
    assert Region(**old).shape == "rect"  # recipes saved before 1.4.6


@pytest.mark.ffmpeg
def test_oval_box_leaves_the_corners(media):
    from core.ops.region_blur import Region, blur_graph

    def luma(regions, x, y):
        g = blur_graph(regions, 1280, 720) + f";[v]crop=4:4:{x}:{y},format=gray,scale=1:1[o]"
        r = subprocess.run(
            [ff.ffmpeg_path(), "-v", "error", "-ss", "1", "-i", media["h264"],
             "-filter_complex", g, "-map", "[o]", "-frames:v", "1", "-f", "rawvideo", "-"],
            capture_output=True, check=True,
        )  # fmt: skip
        return r.stdout[0]

    box = (0.6, 0.6, 0.3, 0.3)  # 768,432 384x216 in pixels
    rect, oval = Region(*box, "box"), Region(*box, "box", shape="oval")
    untouched = luma([], 1146, 434)  # a bright corner of the box
    assert luma([rect], 1146, 434) < 20 and luma([rect], 958, 538) < 20
    assert luma([oval], 958, 538) < 20  # the middle is hidden
    assert untouched > 100 and abs(luma([oval], 1146, 434) - untouched) < 6  # the corner is not


@pytest.mark.ffmpeg
def test_cli_blur_region_oval(media, tmp_path, capsys):
    import json

    from core import cli

    out = tmp_path / "oval.mp4"
    code = cli.main(
        ["blur-region", media["h264"], "--region", "60,60,30,30", "--type", "box",
         "--shape", "oval", "-o", str(out), "--json"]
    )  # fmt: skip
    data = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert code == 0 and data["ok"], data
    corner = _raw("[0:v]crop=4:4:1146:434,format=gray,scale=1:1", str(out))[0]
    middle = _raw("[0:v]crop=4:4:958:538,format=gray,scale=1:1", str(out))[0]
    assert corner > 100 and middle < 20


# ── Text Blurrer: extra time ─────────────────────────────────────────────────


def test_found_lengthened():
    from core.ops.text_find import Found

    f = Found(0.1, 0.1, 0.2, 0.1, 2.0, 3.0)
    assert f.lengthened(0) is f
    longer = f.lengthened(0.5, 10.0)
    assert (longer.start, longer.end) == (1.5, 3.5) and longer.x == f.x
    assert Found(0, 0, 1, 1, 0.2, 5.8).lengthened(0.5, 6.0).start == 0.0
    assert Found(0, 0, 1, 1, 0.2, 5.8).lengthened(0.5, 6.0).end == 6.0
    assert Found(0, 0, 1, 1, 1.0, None).lengthened(0.5, 6.0).end is None


def test_cli_blur_text_offers_extra_time(capsys):
    from core import cli

    with pytest.raises(SystemExit):
        cli.main(["blur-text", "--help"])
    assert "--time-margin" in capsys.readouterr().out


# ── Animated Zoom: handheld shake ────────────────────────────────────────────


def test_with_shake():
    from core.ops import zoom as zm

    still = ("1", "0.5", "0.5")
    assert zm.with_shake(still, 0) == still
    z, fx, fy = zm.with_shake(still, 10)
    assert z == "(1)*1.0870"  # room for 4% either way: 1 / (1 - 0.08)
    assert fx.startswith("(0.5)+0.0400*((") and "sin(2*PI*" in fy and fx != fy


@pytest.mark.ffmpeg
def test_shake_moves_a_still_picture_without_showing_an_edge():
    import statistics

    from core.ops import zoom as zm

    card = "smptehdbars=s=320x180:r=25:d=2,format=yuv420p"

    def frames(exprs, n=(5, 30)):
        chain = zm.zoom_filter(exprs, (320, 180), "25", gpu=False, supersample=False)
        out = []
        for k in n:
            r = subprocess.run(
                [ff.ffmpeg_path(), "-v", "error", "-f", "lavfi", "-i", card, "-vf",
                 f"{chain},trim=start_frame={k},format=gray", "-frames:v", "1",
                 "-f", "rawvideo", "-"],
                capture_output=True, check=True,
            )  # fmt: skip
            out.append(r.stdout)
        return out

    still = ("1", "0.5", "0.5")
    a, b = frames(still)
    assert a == b
    a, b = frames(zm.with_shake(still, 10))
    assert statistics.fmean(abs(x - y) for x, y in zip(a, b, strict=True)) > 1
    white = "color=c=white:s=320x180:r=25:d=2,format=yuv420p"
    chain = zm.zoom_filter(zm.with_shake(still, 10), (320, 180), "25", gpu=False)
    r = subprocess.run(
        [ff.ffmpeg_path(), "-v", "error", "-f", "lavfi", "-i", white, "-vf",
         f"{chain},format=gray", "-f", "rawvideo", "-"],
        capture_output=True, check=True,
    )  # fmt: skip
    assert min(r.stdout) > 200  # every frame filled: no black edge comes into view


# ── Transition Studio: where the cut happens ─────────────────────────────────


def _clip(path="a.mp4", duration=6.0):
    from core.ops import crossfader as xf

    return xf.Clip(path, duration, 1280, 720, 30.0, "30/1", True)


def test_clip_part():
    a = _clip()
    assert a.part() == a and a.input_args() == ["-i", "a.mp4"]
    p = a.part(None, 4.0)
    assert (p.start, p.duration) == (0.0, 4.0)
    q = a.part(1.5, None)
    assert (q.start, q.duration) == (1.5, 4.5) and q.input_args() == ["-ss", "1.500", "-i", "a.mp4"]
    assert q.part(2.0, 5.0).start == 2.0 and q.part(2.0, 5.0).duration == 3.0
    for start, end in ((None, 7.0), (5.0, 4.0), (-1.0, None), (1.0, 1.01)):
        with pytest.raises(ValueError):
            a.part(start, end)
    with pytest.raises(ValueError):
        q.part(1.0, None)  # before the part it already is


def test_build_command_seeks_each_part():
    from core.ops import crossfader as xf

    clips = [_clip("a.mp4").part(None, 4.0), _clip("b.mp4").part(1.5, None)]
    argv, secs = xf.build_command(clips, "out.mp4", xf.Crossfade(1.0, ["fade"]))
    i = argv.index("b.mp4")
    assert argv[i - 3 : i] == ["-ss", "1.500", "-i"] and argv[argv.index("a.mp4") - 1] == "-i"
    assert "trim=duration=4.000000" in argv[argv.index("-filter_complex") + 1]
    assert secs == pytest.approx(4.0 + 4.5 - 1.0)


@pytest.mark.ffmpeg
def test_preview_cut_uses_the_parts(media, tmp_path):
    from core.ops import crossfader as xf

    a = xf.Clip.from_info(ff.probe(media["h264"])).part(None, 3.0)
    b = xf.Clip.from_info(ff.probe(media["h264_b"])).part(2.0, None)
    out = xf.preview_cut([a, b], xf.Crossfade(0.5, ["wipeleft"]), str(tmp_path))
    # 2 s of each side of the cut (0.5 + 1.5), less the 0.5 s they overlap
    assert ff.probe(out, use_cache=False).duration == pytest.approx(3.5, abs=0.15)
