"""Scene Detector: what's done with the scenes found - split into files (exactly,
re-encoded, or losslessly), a picture of each, chapters, a CSV list or an EDL."""

from __future__ import annotations

import csv
import os
from typing import TYPE_CHECKING

from core import ffmpeg as ff
from core import filters as fl
from core.i18n import t
from core.ops import scenes
from core.ops.shared import chapters_cmd
from core.outputs import fresh_folder
from gui.kit import common, dialogs

if TYPE_CHECKING:
    from gui.pages.cutting.scene_detect.page import SceneDetectPage


def split(page: SceneDetectPage) -> None:
    src = page.src_row.path
    info = common.check_source(page, src)
    if info is None or not page.need_scenes(cuts=True):
        return
    folder = page.dir_var.get().strip() or os.path.dirname(src)
    base = os.path.splitext(os.path.basename(src))[0]
    out_dir = fresh_folder(folder, f"{base} scenes")
    ext = os.path.splitext(src)[1].lower() if page.lossless_var.get() else ".mp4"
    page.log_line(
        t(
            "scene_detect.splitting_into_scenes_files_out_dir",
            scenes=len(page.scenes),
            out_dir=out_dir,
        )
    )
    if page.lossless_var.get():
        pattern = os.path.join(out_dir, base).replace("%", "%%") + f"_scene_%03d{ext}"
        page.run_ffmpeg(
            scenes.split_copy_cmd(src, page.scenes, pattern, info.duration),
            on_done=lambda rc: page.show_result(rc, out_dir),
            duration=info.duration,
            output=out_dir,
            inputs=[src],
            name="Scene split",
        )
        return
    # Re-encode: one exact cut per scene, whatever the encoder's keyframe habits.
    name = os.path.join(out_dir, base).replace("%", "%%") + "_scene_%03d.mp4"
    venc = page.encoder.video_encode("mp4")
    cmds = scenes.split_encode_cmds(src, page.scenes, name, venc, has_audio=info.has_audio)
    page.run_ffmpeg_steps(
        cmds,
        on_done=lambda rc: page.show_result(rc, out_dir),
        output=out_dir,
        inputs=[src],
        name="Scene split",
    )


def save_stills(page: SceneDetectPage) -> None:
    """A picture of each scene (its middle frame), numbered, in a new folder."""
    src = page.src_row.path
    info = common.check_source(page, src)
    if info is None or not page.need_scenes(cuts=True):
        return
    base = os.path.splitext(os.path.basename(src))[0]
    out_dir = fresh_folder(page.dir_var.get().strip() or os.path.dirname(src), f"{base} stills")
    name = os.path.join(out_dir, base).replace("%", "%%") + "_scene_%03d.jpg"
    page.log_line(t("scene_detect.saving_stills", n=len(page.scenes), out_dir=out_dir))
    page.run_ffmpeg_steps(
        scenes.stills_cmds(src, page.scenes, name),
        on_done=lambda rc: page.show_result(rc, out_dir),
        output=out_dir,
        inputs=[src],
        name="Scene stills",
    )


def chapters(page: SceneDetectPage) -> None:
    src = page.src_row.path
    info = common.check_source(page, src)
    if info is None or not page.need_scenes(cuts=True):
        return
    ext = os.path.splitext(src)[1].lower()
    if ext not in (".mp4", ".mkv", ".mov", ".m4v"):
        ext = ".mkv"
    out = page.confirm_output(page.suggest_output(src, "chapters", ext), [src], default_ext=ext)
    if not out:
        return
    from core.paths import temp_dir

    meta = fl.write_ffmetadata(
        os.path.join(temp_dir("chapters_"), "meta.txt"),
        chapters=[(a, b, f"Scene {i + 1}") for i, (a, b) in enumerate(page.scenes)],
    )
    page.run_ffmpeg(
        chapters_cmd(src, meta, out),
        on_done=lambda rc: page.show_result(rc, out),
        duration=info.duration,
        output=out,
        inputs=[src],
        name="Add chapters",
    )


def _list_name(page: SceneDetectPage, ext: str) -> str:
    base = os.path.splitext(os.path.basename(page.src_row.path))[0]
    what = "scenes" if page.found == "cuts" else page.found
    return f"{base}_{what}{ext}"


def save_csv(page: SceneDetectPage, out: str = "") -> None:
    if not page.need_scenes():
        return
    out = out or dialogs.ask_save(_list_name(page, ".csv"), kind="text", defaultextension=".csv")
    if not out:
        return
    with open(out, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        first = "scene" if page.found == "cuts" else page.found
        w.writerow([first, "start", "end", "start_seconds", "end_seconds", "length_seconds"])
        for i, (a, b) in enumerate(page.scenes, 1):
            w.writerow(
                [i, ff.format_time(a), ff.format_time(b), f"{a:.3f}", f"{b:.3f}", f"{b - a:.3f}"]
            )
    page.log_line(t("scene_detect.saved_out", out=out), "success")


def save_edl(page: SceneDetectPage, out: str = "") -> None:
    """The list as a CMX 3600 EDL, which editing programs (Resolve, Premiere...) import."""
    if not page.need_scenes():
        return
    out = out or dialogs.ask_save(_list_name(page, ".edl"), kind="edl", defaultextension=".edl")
    if not out:
        return
    src = page.src_row.path
    base = os.path.splitext(os.path.basename(src))[0]
    info = ff.try_probe(src)
    fps = info.fps if info else 25.0
    note = {"black": "Black", "frozen": "Frozen"}.get(page.found, "")
    text = scenes.edl(page.scenes, fps, os.path.basename(src), base, note)
    with open(out, "w", encoding="ascii", errors="replace", newline="\r\n") as fh:
        fh.write(text)
    page.log_line(t("scene_detect.saved_out", out=out), "success")
