"""The Vision pack's tools: faces, cut-outs, tracking, sounds, Background
Remover, Beauty & Skin, Auto Highlights, Privacy Blur's following, and
Webcam Studio (a video stands in for the camera)."""

from __future__ import annotations

import os
import subprocess
import time

import pytest

from core import ffmpeg as ff
from core import packs

pytestmark = pytest.mark.skipif(not packs.available(), reason="the Vision pack is not installed")

DATA = os.path.join(os.path.dirname(__file__), "data")
FACE = os.path.join(DATA, "face_a.jpg")
OTHER = os.path.join(DATA, "face_b.jpg")


@pytest.fixture(scope="module")
def moving_face(tmp_path_factory) -> str:
    """3 s of a face drifting about, with a tone (stands in for a camera)."""
    out = str(tmp_path_factory.mktemp("vision") / "face_move.mp4")
    graph = (
        "[0]scale=720:800,zoompan=z='1.15':x='iw/2-(iw/zoom/2)+40*sin(on/15)':"
        "y='ih/2-(ih/zoom/2)+20*cos(on/12)':d=1:s=640x720:fps=30,format=yuv420p[v]"
    )
    subprocess.run(
        [ff.ffmpeg_path(), "-v", "error", "-y", "-loop", "1", "-i", FACE, "-f", "lavfi", "-i", "sine=f=300:d=3",
         "-filter_complex", graph, "-map", "[v]", "-map", "1:a", "-t", "3", "-c:v", "libx264",
         "-preset", "ultrafast", out],
        check=True, timeout=120,
    )  # fmt: skip
    return out


def _read(path: str):
    from core.vision import cv2

    return cv2().imread(path)


# ── the building blocks ───────────────────────────────────────────────────────


def test_faces_are_found_with_their_features_and_lean():
    from core.vision import cv2, faces

    cv = cv2()
    img = cv.copyMakeBorder(_read(FACE), 150, 150, 150, 150, cv.BORDER_REPLICATE)
    h, w = img.shape[:2]
    base = faces.FaceFinder().find(img)[0]
    assert base.mesh is not None and base.mesh.shape == (478, 2)
    assert 0.0 <= base.mouth_open < 0.3 and base.eyes_open > 0.18
    turned = cv.warpAffine(img, cv.getRotationMatrix2D((w / 2, h / 2), 25, 1), (w, h))
    leaned = faces.FaceFinder().find(turned)[0]
    assert leaned.roll - base.roll == pytest.approx(-25, abs=4)
    big = cv.resize(img, None, fx=3, fy=3)  # a face far bigger than YuNet's range
    assert faces.FaceFinder(mesh=False).find(big)


def test_people_are_cut_out_cleanly():
    from core.vision import matting

    img = _read(FACE)
    mask = matting.Matte("people", steady=0).mask(img)
    h, w = mask.shape
    assert mask.shape == img.shape[:2]
    assert mask[h // 2, w // 2] > 0.9  # the face
    assert mask[5, 5] < 0.1 and mask[5, w - 5] < 0.1  # the backdrop's corners


def test_scene_match_moves_colour_towards_the_scene():
    import numpy as np

    from core.vision import harmonize, matting

    img = _read(FACE)
    mask = matting.Matte("people", steady=0).mask(img)
    blue = np.zeros_like(img)
    blue[:] = (200, 60, 20)
    matched = harmonize.SceneMatch(ease=0).blend(img, mask, blue)
    plain = matting.composite(img, mask, blue)
    inside = mask > 0.9
    assert matched[inside][:, 0].mean() > plain[inside][:, 0].mean() + 5  # bluer


def test_a_moving_thing_is_followed(moving_face):
    from core.vision import faces, frames, tracking

    clip = frames.open_clip(moving_face)
    finder = faces.FaceFinder(mesh=False)
    truth = []
    for image in frames.frames(clip):
        x, y, w, h = finder.find(image)[0].box
        truth.append(((x + w / 2) / clip.width, (y + h / 2) / clip.height))
    x, y, w, h = finder.find(next(frames.frames(clip)))[0].box
    box = (x / clip.width, y / clip.height, w / clip.width, h / clip.height)
    spots = tracking.follow(moving_face, 0, box)
    assert len(spots) == pytest.approx(len(truth), abs=2)
    worst = max(abs(s.x - tx) + abs(s.y - ty) for s, (tx, ty) in zip(spots, truth, strict=False))
    assert worst < 0.08
    kept = tracking.thin(spots)
    assert 2 <= len(kept) < len(spots)


def test_sounds_are_named(tmp_path):
    from core.vision import sounds

    wav = str(tmp_path / "tone.wav")
    subprocess.run(
        [ff.ffmpeg_path(), "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=440:d=3", wav],
        check=True,
        timeout=60,
    )
    moments = sounds.listen(wav, 3.0)
    assert len(moments) >= 4
    assert set(moments[0].scores) == set(sounds.LIVELY)
    assert len(sounds.class_names()) == 521


def test_stickers_sit_on_the_face_and_lean_with_it():
    from core.vision import faces
    from core.webcam import stickers

    img = _read(FACE)
    face = faces.FaceFinder().find(img)[0]
    for sticker in stickers.STICKERS:
        out = stickers.wear(img.copy(), face, sticker)
        assert out.shape == img.shape
    glasses = stickers.wear(img.copy(), face, "sunglasses")
    (lx, ly), _right = stickers.eye_centres(face)
    assert glasses[round(ly), round(lx)].mean() < 60  # a dark lens over the eye


def test_the_face_replacer_puts_one_face_on_another():
    import numpy as np

    from core.vision import faces
    from core.webcam import faceswap

    me, them = _read(FACE), _read(OTHER)
    mine = faces.FaceFinder().find(me)[0]
    theirs = faces.FaceFinder().find(them)[0]
    h, w = them.shape[:2]
    swap = faceswap.FaceReplacer(target=(theirs.centre[0] / w, theirs.centre[1] / h))
    out = swap.apply(them.copy(), mine, me)
    assert out.shape == them.shape
    x, y, bw, bh = (int(v) for v in theirs.box)
    assert np.abs(out[y : y + bh, x : x + bw].astype(int) - them[y : y + bh, x : x + bw]).mean() > 8


def test_every_live_effect_runs():
    from core.webcam import looks

    img = _read(FACE)
    state = looks.FxState()
    for i, fx in enumerate(looks.EFFECTS):
        out = looks.effect(img, fx, i * 0.3, state)
        assert out.shape == img.shape and out.dtype == img.dtype, fx
    adjusted = looks.adjust(
        img, looks.Adjust(brightness=0.3, warmth=0.5, low_light=True, sharpness=0.4)
    )
    assert adjusted.shape == img.shape


def test_an_editable_take_renders_with_a_new_look(moving_face, tmp_path):
    from core.vision import frames
    from core.webcam import compose, overlays, record, sources

    take = record.Take(
        str(tmp_path), 2.0, "", [[], [record.Segment(moving_face, 0.0, 0.0, 2.0)]], {0: OTHER}
    )
    scene = compose.Scene(
        640, 360, 25,
        (compose.Layer(source=sources.Spec(kind="picture", paths=(OTHER,))),
         compose.Layer(cutout="people", stickers=("crown",), match_scene=0.5)),
        title=overlays.Title(text="Hello"),
    ).with_layout("corner")  # fmt: skip
    out = str(tmp_path / "take.mp4")
    sound = record.Sound("", "", 1.0, 0.5)
    how = frames.Output(["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"])
    assert record.render_take(take, scene, sound, out, how)
    info = ff.probe(out, use_cache=False)
    assert (info.width, info.height) == (640, 360)
    assert info.duration == pytest.approx(2.0, abs=0.2) and info.has_audio


# ── the pages ─────────────────────────────────────────────────────────────────


@pytest.mark.gui
def test_background_remover_page(ui, outdir, moving_face):
    tab = ui.open("Background Remover")
    tab.load_file(moving_face)
    ui.wait_for(lambda: tab.compare.view_after.make_frame is not None, 30)
    tab.back_var.set(tab_bg_label("colour"))
    tab._background_changed()
    out = str(outdir / "cut.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(300)
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    assert ff.probe(out, use_cache=False).duration == pytest.approx(3.0, abs=0.2)


def tab_bg_label(code: str) -> str:
    from tabs.visuals.bg_remove import BACKGROUNDS

    return BACKGROUNDS[code]


@pytest.mark.gui
def test_beauty_page(ui, outdir, moving_face):
    tab = ui.open("Beauty & Skin")
    tab.load_file(moving_face)
    tab._preset("Soft")
    out = str(outdir / "soft.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(300)
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    assert os.path.isfile(out)


@pytest.mark.gui
def test_auto_highlights_page(ui, moving_face):
    from core.tools import ToolId

    tab = ui.open("Auto Highlights")
    tab.load_file(moving_face)
    tab.length_var.set(5)
    tab.count_var.set(2)
    tab.speech_var.set(False)
    tab.find()
    ui.wait_idle(300)
    task = getattr(tab, "last_task", None)
    assert tab.found, (
        ui.dialogs.errors(),
        task.error if task else None,
        tab.console.get("1.0", "end")[-600:],
    )
    tab.tree.selection_set("0")
    tab.to_timeline()
    page = ui.app.current()
    assert ui.app.current_page is ToolId.TIMELINE_EDITOR
    ui.wait_for(
        lambda: any(c.path == moving_face for tr in page.project.tracks for c in tr.clips), 30
    )


@pytest.mark.gui
def test_privacy_blur_follows_a_region(ui, moving_face):
    from core.ops.region_blur import Region

    tab = ui.open("Privacy Blur")
    tab.src_row.set(moving_face)
    tab._source_changed(moving_face)
    tab.regions[:] = [Region(0.3, 0.15, 0.4, 0.4)]
    tab._relist(0)
    tab.follow()
    ui.wait_idle(300)
    assert len(tab.regions[0].track) >= 2, ui.dialogs.errors()


@pytest.mark.gui
def test_webcam_studio_records_an_editable_take_and_saves_it(ui, outdir, moving_face):
    from tabs.kit.webcam_panels import KINDS

    tab = ui.open("Webcam Studio")
    tab._start()
    tab.select(tab.stack.layers[0].key)
    tab.source_panel.kind.set(KINDS["video"])
    tab.source_panel.set_paths([moving_face])
    tab.editor.sticker_vars["party_hat"].set(True)
    ui.wait_for(lambda: tab.studio is not None and tab.studio.preview()[1] > 5, 60)
    tab.takes.toggle_record()
    time.sleep(1.5)
    tab.takes.toggle_record()
    ui.wait_for(lambda: tab.takes.take is not None, 60)
    tab.studio.stop()  # the live preview isn't needed to save (and keeps the app busy)
    tab.editor.texts["effect"].set("vintage")
    out = str(outdir / "webcam.mp4")
    tab.out_row.set(out)
    tab.takes.save_take()
    ui.wait_idle(300)
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(1.5, abs=0.5) and (info.width, info.height) == (1280, 720)
    tab.takes.discard_take(quiet=True)


def test_a_layer_can_bounce_about_like_a_screensaver():
    from core.webcam import compose

    layer = compose.Layer(size=0.3, motion="bounce", motion_speed=2)
    spots = [compose.moving(layer, 0.3, 0.3, i / 30) for i in range(600)]
    xs = [s.x for s, _b in spots]
    ys = [s.y for s, _b in spots]
    assert min(xs) == pytest.approx(0.15, abs=0.01) and max(xs) == pytest.approx(0.85, abs=0.01)
    assert min(ys) >= 0.149 and max(ys) <= 0.851  # always wholly on screen
    assert spots[-1][1] >= 4  # it bounced
    for motion in ("drift", "orbit", "bob"):
        moved = [
            compose.moving(compose.Layer(size=0.3, motion=motion), 0.3, 0.3, i / 10)[0]
            for i in range(300)
        ]
        assert all(0.149 <= m.x <= 0.851 and 0.149 <= m.y <= 0.851 for m in moved), motion


def test_looking_for_the_pack_creates_no_folders(tmp_path, monkeypatch):
    data = tmp_path / "nowhere"
    monkeypatch.setenv("CROSSFADER_DATA_DIR", str(data))
    packs.folder(packs.VISION)
    packs.state(packs.VISION)
    assert not data.exists()  # only unpacking makes it
