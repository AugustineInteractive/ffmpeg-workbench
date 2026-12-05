"""1.4.6 additions to the first group of visual tools, engine side: what each
new setting means, and real renders that show it does what it says."""

from __future__ import annotations

import itertools
import os
import re
import subprocess
from collections.abc import Mapping, Sequence

import pytest

from core import ffmpeg as ff
from core import packs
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


# ── LUT Applicator: a conversion LUT first ───────────────────────────────────


def _one_d(path, lo: float, hi: float) -> str:
    path.write_text(f"LUT_1D_SIZE 2\n{lo} {lo} {lo}\n{hi} {hi} {hi}\n")
    return str(path)


def test_without_a_first_lut_the_chain_is_as_before(media):
    from core.ops import lut

    assert lut.build_chain(media["cube"], intensity=0.5) == lut.build_chain(
        media["cube"], intensity=0.5, first=""
    )


@pytest.mark.ffmpeg
@pytest.mark.parametrize(
    "intensity,expected",
    [(1.0, 0x5F), (0.5, 0x8F)],  # invert first (0x40 -> 0xBF), then halve
)
def test_the_first_lut_converts_and_the_look_goes_on_top(tmp_path, intensity, expected):
    from core.ops import lut

    invert = _one_d(tmp_path / "invert.cube", 1, 0)
    halve = _one_d(tmp_path / "halve.cube", 0, 0.5)
    vf = lut.build_chain(halve, intensity=intensity, first=invert)
    px = _rgb_frame(vf, 64, 36, colour="404040")
    middle = px[(18 * 64 + 32) * 3]
    # the look blends with the converted picture (0xBF), not the original (0x40)
    assert abs(middle - expected) <= 8, hex(middle)


@pytest.mark.ffmpeg
def test_a_hald_image_can_be_either_lut(media, tmp_path):
    from core.ops import lut

    hald = str(tmp_path / "hald.png")
    _run(
        [
            ff.ffmpeg_path(),
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "haldclutsrc=8",
            "-frames:v",
            "1",
            "-update",
            "1",
            hald,
        ]
    )
    for first, look in ((hald, media["cube"]), (media["cube"], hald)):
        vf = lut.build_chain(look, intensity=0.6, first=first)
        _run(
            [
                ff.ffmpeg_path(),
                "-v",
                "error",
                "-t",
                "0.3",
                "-i",
                media["h264"],
                "-vf",
                vf,
                "-f",
                "null",
                "-",
            ]
        )


# ── Basic Colour Corrector: auto levels and white balance ────────────────────


def test_auto_fixes_come_before_the_sliders_and_are_off_by_default():
    from core.ops import color_correct as cc

    assert cc.full_chain(cc.DEFAULTS) == ""
    assert cc.full_chain({"saturation": 1.2}) == cc.build_chain({"saturation": 1.2})
    chain = cc.full_chain({"saturation": 1.2}, cc.AutoLevels.CONTRAST, white_balance=True)
    assert chain.startswith("grayworld,normalize=") and chain.endswith("eq=saturation=1.200")
    assert "independence=0" in chain
    assert "independence=1" in cc.auto_chain(cc.AutoLevels.COLOUR, False)


def _dull_frame(vf: str) -> tuple[list[int], list[int], list[int]]:
    """A flat, orange-tinted test picture with *vf* on it: its R, G and B values."""
    src = "testsrc2=size=160x90:rate=25:duration=2,lutrgb=r=60+val*0.5:g=60+val*0.5:b=50+val*0.35"
    r = subprocess.run(
        [
            ff.ffmpeg_path(),
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            src,
            "-vf",
            vf or "null",
            "-ss",
            "1",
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
    px = r.stdout
    return list(px[0::3]), list(px[1::3]), list(px[2::3])


def _spread(values: list[int]) -> int:
    s = sorted(values)
    return s[len(s) * 99 // 100] - s[len(s) // 100]


@pytest.mark.ffmpeg
def test_auto_levels_stretch_the_contrast_and_colour_takes_out_the_cast():
    from core.ops import color_correct as cc

    r0, g0, b0 = _dull_frame("")
    _r1, g1, _b1 = _dull_frame(cc.full_chain({}, cc.AutoLevels.CONTRAST))
    assert _spread(g1) > _spread(g0) * 1.4  # more contrast
    r2, _g2, b2 = _dull_frame(cc.full_chain({}, cc.AutoLevels.COLOUR))

    def cast(r: list[int], b: list[int]) -> float:
        return (sum(r) - sum(b)) / len(r)

    assert abs(cast(r2, b2)) < abs(cast(r0, b0)) * 0.5  # blue brought back up to red
    _r3, _g3, b3 = _dull_frame(cc.full_chain({}, white_balance=True))
    assert sum(b3) > sum(b0) * 1.1  # the orange cast is cooled


# ── Colour Match: whole-histogram matching ───────────────────────────────────


def _flat(lo: int, hi: int) -> tuple[int, ...]:
    return tuple(100 if lo <= v <= hi else 0 for v in range(256))


def test_histogram_map_moves_values_to_the_same_place_in_the_reference():
    from core.ops import color_match as cm

    same = cm.histogram_map(_flat(0, 255), _flat(0, 255))
    assert all(abs(m - v) < 1.5 for v, m in enumerate(same))
    up = cm.histogram_map(_flat(0, 127), _flat(128, 255))
    assert all(abs(up[v] - (128 + v)) < 4 for v in range(4, 124))  # shifted up by half
    assert all(b >= a for a, b in itertools.pairwise(up))  # never decreasing
    assert cm.histogram_map(_flat(0, 127), (0,) * 256)[50] == 50  # nothing to match


def test_histogram_lut_strength_and_channels():
    from core.ops import color_match as cm

    src = {ch: _flat(0, 127) for ch in "RGB"}
    ref = {ch: _flat(128, 255) for ch in "RGB"}
    rows = cm.histogram_lut(src, ref, strength=0.0).splitlines()
    assert rows[0] == "LUT_1D_SIZE 256" and len(rows) == 257
    assert rows[1 + 255] == "1.000000 1.000000 1.000000"  # strength 0: unchanged
    red_only = cm.histogram_lut(src, ref, channels="R").splitlines()[1 + 60].split()
    assert float(red_only[0]) > 0.7 and float(red_only[1]) == pytest.approx(60 / 255, abs=1e-5)
    assert cm.build_histogram_filter(src, ref, channels="") == ""


def _cdf_distance(a: tuple[int, ...], b: tuple[int, ...]) -> float:
    """How far, in levels on average, one histogram's pixels sit from the other's
    (the area between their cumulative curves)."""
    ta, tb, ca, cb, area = sum(a), sum(b), 0, 0, 0.0
    for x, y in zip(a, b, strict=True):
        ca, cb = ca + x, cb + y
        area += abs(ca / ta - cb / tb)
    return area


@pytest.mark.ffmpeg
def test_histogram_matching_lands_closer_than_average_and_spread(tmp_path):
    from core.ops import color_match as cm

    def clip(name: str, look: str) -> str:
        out = str(tmp_path / name)
        _run(
            [
                ff.ffmpeg_path(),
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"testsrc2=size=320x180:rate=25:duration=2,{look}",
                "-c:v",
                "ffv1",
                out,
            ]
        )
        return out

    # the clip: dark and crushed; the reference: bright, lifted shadows
    src = clip("src.mkv", "lutrgb=r=val*val/255:g=val*val/255:b=val*val/300")
    ref = clip("ref.mkv", "lutrgb=r=60+val*0.7:g=50+val*0.75:b=40+val*0.8")
    a_src, a_ref = cm.analyse(src), cm.analyse(ref)
    results = {}
    for name, vf in (
        ("spread", cm.build_filter(a_src.stats, a_ref.stats)),
        ("histogram", cm.build_histogram_filter(a_src.hist, a_ref.hist)),
    ):
        out = str(tmp_path / f"{name}.mkv")
        _run([ff.ffmpeg_path(), "-v", "error", "-i", src, "-vf", vf, "-c:v", "ffv1", out])
        got = cm.analyse(out).hist
        results[name] = max(_cdf_distance(got[ch], a_ref.hist[ch]) for ch in "RGB")
    assert results["histogram"] < 3  # levels
    assert results["histogram"] < results["spread"]


# ── Video Scopes: checking the whole video ───────────────────────────────────


def _feed(check, samples: Sequence[tuple[float, Mapping[str, float]]]) -> None:
    for at, values in samples:
        check.feed(f"[Parsed_metadata_5 @ 0x1] frame:0    pts:0       pts_time:{at}")
        for key, value in values.items():
            check.feed(f"[Parsed_metadata_5 @ 0x1] lavfi.signalstats.{key}={value}")


def test_levels_check_joins_samples_into_stretches():
    from core.ops import scopes as sc

    check = sc.LevelsCheck()
    fine = {"YAVG": 120, "YHIGH": 200, "BRNG": 0}
    blown = {"YAVG": 160, "YHIGH": 235, "BRNG": 0}
    _feed(check, [(0, fine), (0.5, blown), (1.0, blown), (1.5, fine), (2.0, blown), (2.5, fine)])
    _feed(check, [(3.0, fine), (3.5, {"YAVG": 20, "YHIGH": 40, "BRNG": 0.2}), (4.0, fine)])
    assert check.findings() == [
        sc.Finding(0.5, 2.5, sc.Issue.BLOWN),  # one fine sample between doesn't split it
        sc.Finding(3.5, 4.0, sc.Issue.DARK),
        sc.Finding(3.5, 4.0, sc.Issue.ILLEGAL),
    ]
    assert sc.LevelsCheck().findings() == []


@pytest.mark.ffmpeg
def test_levels_check_finds_what_is_wrong_in_a_real_video(tmp_path):
    from core.ops import scopes as sc

    src = str(tmp_path / "levels.mkv")
    size = "size=320x180:rate=25:duration=2"
    graph = (
        f"testsrc2={size}[a];color=c=0x101010:{size}[b];color=c=white:{size}[c];"
        f"testsrc2={size},format=yuv420p,lutyuv=y=val*1.4[d];"
        "[a][b][c][d]concat=n=4:v=1:a=0,format=yuv420p[v]"
    )
    _run(
        [
            ff.ffmpeg_path(),
            "-v",
            "error",
            "-filter_complex",
            graph,
            "-map",
            "[v]",
            "-c:v",
            "ffv1",
            src,
        ]
    )
    check = sc.LevelsCheck()
    r = subprocess.run(sc.check_cmd(src), capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-800:]
    for line in r.stderr.splitlines():
        check.feed(line)
    found = {(f.issue, round(f.start), round(f.end)) for f in check.findings()}
    assert (sc.Issue.DARK, 2, 4) in found
    assert any(issue is sc.Issue.BLOWN and start == 4 for issue, start, _end in found)
    assert any(issue is sc.Issue.ILLEGAL and start == 6 for issue, start, _end in found)
    assert not any(start < 2 for _issue, start, _end in found)  # the test pattern is fine


# ── Speed Ramper: make it last ───────────────────────────────────────────────


@pytest.mark.parametrize(
    "text,seconds", [("15", 15.0), ("1:30", 90.0), (" 2.5 ", 2.5), ("0", None), ("soon", None)]
)
def test_parse_length(text, seconds):
    from core.ops import speed_ramp as sr

    if seconds is None:
        with pytest.raises(ValueError):
            sr.parse_length(text)
    else:
        assert sr.parse_length(text) == seconds


def test_fitting_keeps_the_ramp_shape_and_hits_the_length():
    from core.ops import speed_ramp as sr

    assert sr.fit_speed(60.0, 15.0) == 4.0
    points = [(2.0, 1.0), (4.0, 3.0), (7.0, 0.5)]  # unsorted times work too
    speeds = sr.fit_ramp(points, 10.0, 4.0)
    fitted = [(tm, sp) for (tm, _old), sp in zip(points, speeds, strict=True)]
    assert sr.output_duration(sr.normalise_points(fitted, 10.0)) == pytest.approx(4.0)
    ratios = {round(new / old, 9) for (_tm, old), new in zip(points, speeds, strict=True)}
    assert len(ratios) == 1  # one factor for every point: the same curve, faster


# ── Deshaker: the motion analysis kept for the next try ─────────────────────


def test_the_kept_analysis_follows_the_file_and_the_analysis_settings(tmp_path):
    import os

    from core.ops import deshake as ds

    src = tmp_path / "clip.mp4"
    src.write_bytes(b"x" * 100)
    folder = str(tmp_path / "kept")
    base = ds.Stabilise(shakiness=5, accuracy=15, smoothing=10)
    path = ds.analysis_path(str(src), base, folder)
    assert path is not None and path.startswith(folder)
    # what only pass 2 uses doesn't matter; what pass 1 uses does
    same = ds.Stabilise(shakiness=5, accuracy=15, smoothing=40, zoom=5, edges="black")
    assert ds.analysis_path(str(src), same, folder) == path
    for changed in (
        ds.Stabilise(shakiness=8, accuracy=15),
        ds.Stabilise(shakiness=5, accuracy=9),
        ds.Stabilise(shakiness=5, accuracy=15, tripod=True),
    ):
        assert ds.analysis_path(str(src), changed, folder) != path
    os.utime(src, ns=(1, 1))  # the file changed
    assert ds.analysis_path(str(src), base, folder) != path
    assert ds.analysis_path(str(tmp_path / "gone.mp4"), base, folder) is None


def test_only_the_newest_analyses_are_kept(tmp_path):
    import os

    from core.ops import deshake as ds

    made = tmp_path / "transforms.trf"
    made.write_text("motion")
    folder = tmp_path / "kept"
    for i in range(5):
        ds.keep_analysis(str(made), str(folder / f"{i}.trf"), keep=3)
        os.utime(folder / f"{i}.trf", (1000 + i, 1000 + i))
    assert sorted(os.listdir(folder)) == ["2.trf", "3.trf", "4.trf"]
    assert (folder / "4.trf").read_text() == "motion"


# ── Background Remover: colour pop and the mask alone (Vision pack) ──────────

FACE = os.path.join(os.path.dirname(__file__), "data", "face_a.jpg")
needs_vision = pytest.mark.skipif(not packs.available(), reason="the Vision pack is not installed")


@needs_vision
def test_colour_pop_greys_the_background_and_keeps_the_person():
    from core.ops import cutout
    from core.vision import cv2

    img = cv2().imread(FACE)
    h, w = img.shape[:2]
    out = cutout.processor(cutout.Cutout(background="grey", steady=0), w, h)(img, 0, 0.0)
    b, g, r = (int(v) for v in out[5, 5])
    assert max(b, g, r) - min(b, g, r) <= 2  # the backdrop's corner: grey
    assert (out[h // 2, w // 2] == img[h // 2, w // 2]).all()  # the face: as it was


@needs_vision
def test_the_mask_alone_is_white_on_black():
    from core.ops import cutout
    from core.vision import cv2

    img = cv2().imread(FACE)
    h, w = img.shape[:2]
    cut = cutout.Cutout(background="mask", steady=0)
    out = cutout.processor(cut, w, h)(img, 0, 0.0)
    assert out.shape == img.shape
    assert (out[:, :, 0] == out[:, :, 1]).all() and (out[:, :, 1] == out[:, :, 2]).all()
    assert out[h // 2, w // 2, 0] > 230 and out[5, 5, 0] < 25
    assert cutout.check(cut, "matte.mp4") == ""  # an ordinary video, not a see-through one


# ── Beauty & Skin: lip colour and skin texture (Vision pack) ─────────────────


@needs_vision
def test_tint_changes_the_colour_but_keeps_the_light():
    import numpy as np

    from core.ops import beauty
    from core.vision import cv2

    patch = np.full((8, 8, 3), 120, dtype=np.float32)  # grey
    patch[4:, :] = 60  # with a darker half: the shading must survive
    mask = np.ones((8, 8), dtype=np.float32)
    out = beauty.tint(patch, mask, "#c02040", 1.0)

    def lab(img):
        return cv2().cvtColor(np.rint(img).astype(np.uint8), cv2().COLOR_BGR2LAB).astype(int)

    before, after = lab(patch), lab(out)
    assert after[0, 0, 1] > before[0, 0, 1] + 20  # redder
    assert abs(after[0, 0, 0] - before[0, 0, 0]) < 12  # about as light
    assert after[0, 0, 0] > after[6, 0, 0] + 20  # the darker half stays darker
    assert (beauty.tint(patch, mask, "#c02040", 0.0) == patch).all()


@needs_vision
def test_lips_take_the_colour_and_nothing_else_changes():
    import numpy as np

    from core.ops import beauty
    from core.vision import cv2, faces

    cv = cv2()
    img = cv.copyMakeBorder(cv.imread(FACE), 150, 150, 150, 150, cv.BORDER_REPLICATE)
    found = faces.FaceFinder().find(img)
    assert found and found[0].mesh is not None
    look = beauty.Look(smooth=0, tone=0, eyes=0, teeth=0, glow=0, lips=1.0, lip_colour="#2040ff")
    assert not look.nothing
    out = beauty.Retoucher(look).apply(img, found)
    lips = beauty.lips_mask(img.shape[:2], found[0].mesh, 2) > 0.8
    assert lips.sum() > 50
    blue_before = img[lips][:, 0].astype(float).mean()
    blue_after = out[lips][:, 0].astype(float).mean()
    assert blue_after > blue_before + 25  # the lips turned bluer
    assert np.array_equal(out[:100], img[:100])  # well away from the mouth: untouched


@needs_vision
def test_skin_texture_is_set_by_the_look():
    from core.ops import beauty
    from core.vision import cv2, faces

    cv = cv2()
    img = cv.copyMakeBorder(cv.imread(FACE), 150, 150, 150, 150, cv.BORDER_REPLICATE)
    found = faces.FaceFinder().find(img)

    def detail(texture: float) -> float:
        look = beauty.Look(smooth=1.0, tone=0, eyes=0, teeth=0, texture=texture)
        out = beauty.Retoucher(look).apply(img, found)
        x, y, w, h = (int(v) for v in found[0].box)
        cheek = out[y + h // 2 : y + h // 2 + 30, x + w // 5 : x + w // 5 + 30]
        return float(cv.Laplacian(cv.cvtColor(cheek, cv.COLOR_BGR2GRAY), cv.CV_64F).var())

    assert detail(1.0) > detail(0.0) * 1.3  # more texture kept, more fine detail
