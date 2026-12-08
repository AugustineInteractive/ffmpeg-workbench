"""core/metaclean_run.py - the Metadata Cleaner's job: each file cleaned into a copy
(core/metaclean.py for video and sound, core/photo_meta.py for photos), then
checked again, with what's still there said in the job's log."""

from __future__ import annotations

import logging
import os

from core import ffmpeg as ff
from core import metaclean as mc
from core import photo_meta as pm
from core.i18n import t
from core.queue_manager import TaskContext

logger = logging.getLogger("crossfader.system.metadata_cleaner")


def outputs(files: list[str], folder: str | None) -> list[tuple[str, str]]:
    """(source, cleaned copy) for every file, no two copies with the same name."""
    jobs: list[tuple[str, str]] = []
    taken: set[str] = set()
    for src in files:
        out = mc.free_output(src, folder)
        while out in taken:
            base, ext = os.path.splitext(out)
            out = f"{base}_{len(taken)}{ext}"
        taken.add(out)
        jobs.append((src, out))
    return jobs


def clean_one(
    ctx: TaskContext,
    src: str,
    out: str,
    opts: dict[str, bool],
    removed: int,
    keep: list[mc.Finding],
    tags: dict[str, str],
) -> str | None:
    """Clean *src* into *out*, then check what's left; why it failed, or None."""
    part = f"{os.path.splitext(out)[0]}.part{os.path.splitext(out)[1]}"
    if pm.is_photo(src):
        return clean_photo(ctx, src, out, part, bool(tags))
    try:
        info = ff.probe(src)
        choice = mc.CleanOptions(**opts, keep=tuple(keep), tags=tuple(tags.items()))
        argv, notes = mc.clean_command(info, src, part, choice)
        for n in notes:
            ctx.log("  " + n)
        ctx.run(argv, duration=info.duration or None)
        os.replace(part, out)
        after = mc.inspect(ff.probe(out, use_cache=False))
        after += mc.stream_notes(out) if opts["deep"] else []
        kept = {k: opts[k] for k in ("keep_chapters", "keep_cover", "keep_subtitles")}
        allowed = [(f.label, f.value) for f in keep] + list(tags.items())
        for f in mc.leftovers(after, **kept, allowed=allowed):
            ctx.log("  still there: " + f.line())
        ctx.log(
            t(
                "metadata_cleaner.out_removed_item_s_removed",
                out=os.path.basename(out),
                removed=removed,
            )
        )
        return None
    except ff.CancelledError:
        if os.path.exists(part):
            os.remove(part)
        raise
    except Exception as exc:  # the file's job reports any failure, and its half-written copy goes
        logger.debug("work: best-effort step failed", exc_info=True)
        if os.path.exists(part):
            os.remove(part)
        reason = (str(exc).strip().splitlines() or [type(exc).__name__])[-1]
        ctx.log(f"  ✖ {reason}")
        return reason


def clean_photo(ctx: TaskContext, src: str, out: str, part: str, tagged: bool) -> str | None:
    """A photo: its metadata blocks left out, the picture copied as it is."""
    try:
        for note in pm.clean(src, part):
            ctx.log("  " + note)
        os.replace(part, out)
    except (pm.PhotoError, OSError) as exc:
        if os.path.exists(part):
            os.remove(part)
        ctx.log(f"  ✖ {exc}")
        return str(exc)
    if tagged:
        ctx.log("  " + t("metadata_cleaner.photos_get_no_new_tags"))
    for f in pm.inspect(out):
        ctx.log("  still there: " + f.line())
    ctx.log(t("metadata_cleaner.photo_cleaned", out=os.path.basename(out)))
    return None


def findings(path: str) -> list[mc.Finding] | None:
    """What *path* gives away (a photo's metadata blocks, or a video or sound
    file's tags and tracks), or None when it can't be read."""
    if pm.is_photo(path):
        try:
            return pm.inspect(path)
        except pm.PhotoError:
            return None
    info = ff.try_probe(path)
    return None if info is None else mc.inspect(info) + mc.stream_notes(path)


def clean_all(
    ctx: TaskContext,
    jobs: list[tuple[str, str]],
    opts: dict[str, bool],
    removed: dict[str, int],
    keep: dict[str, list[mc.Finding]],
    tags: dict[str, str],
) -> int:
    """Every file of *jobs* cleaned in turn; RuntimeError naming those that failed."""
    failed: list[tuple[str, str]] = []
    for i, (src, out) in enumerate(jobs):
        ctx.span(i / len(jobs), (i + 1) / len(jobs))
        ctx.log(f"[{i + 1}/{len(jobs)}] {os.path.basename(src)}")
        reason = clean_one(ctx, src, out, opts, removed[src], keep[src], tags)
        if reason:
            failed.append((src, reason))
    if failed:
        raise RuntimeError(
            f"{len(failed)} of {len(jobs)} file(s) failed:\n"
            + "\n".join(f"• {os.path.basename(s)}: {r}" for s, r in failed)
        )
    return 0
