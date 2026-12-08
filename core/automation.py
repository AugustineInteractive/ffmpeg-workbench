"""
core/automation.py - running a tool's settings on files without a person
choosing each one: which files of a folder, what each result is called, when a
file still being copied into a watched folder is ready, and what a job file run
from the command line works on.

The window's parts (gui/kit/job_runner.py, the Batch Processor, Watch Folder)
and ``--job`` (gui/job_cli.py) read their fields and ask here; nothing in
this file touches the window.
"""

from __future__ import annotations

import os
import re
import string
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Final, cast

from core.outputs import free_name

# ── which files ──────────────────────────────────────────────────────────────

VIDEO: Final = frozenset(
    [
        ".mp4",
        ".mov",
        ".mkv",
        ".avi",
        ".webm",
        ".flv",
        ".m4v",
        ".mts",
        ".m2ts",
        ".ts",
        ".mxf",
        ".wmv",
        ".mpg",
        ".mpeg",
        ".3gp",
        ".ogv",
    ]
)
AUDIO: Final = frozenset(
    [
        ".mp3",
        ".wav",
        ".flac",
        ".aac",
        ".m4a",
        ".ogg",
        ".oga",
        ".opus",
        ".wma",
        ".aif",
        ".aiff",
        ".ac3",
        ".eac3",
        ".mka",
        ".caf",
    ]
)
PICTURES: Final = frozenset(
    [".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff", ".gif", ".avif", ".heic"]
)
#: Every extension a bare word may name ("mp4"); others need their dot (".xyz").
_KNOWN: Final = VIDEO | AUDIO | PICTURES
#: Words a person may type for a kind of file (both spellings, singular and plural).
_WORDS: Final[Mapping[str, frozenset[str]]] = {
    "video": VIDEO,
    "videos": VIDEO,
    "audio": AUDIO,
    "sound": AUDIO,
    "sounds": AUDIO,
    "music": AUDIO,
    "picture": PICTURES,
    "pictures": PICTURES,
    "image": PICTURES,
    "images": PICTURES,
    "photo": PICTURES,
    "photos": PICTURES,
    "media": VIDEO | AUDIO,
}
DEFAULT_TYPES: Final = "video"

#: Endings of files that are still arriving: browsers', torrent clients', copy tools'.
_PARTIAL: Final = (
    ".part",
    ".partial",
    ".tmp",
    ".temp",
    ".crdownload",
    ".download",
    ".opdownload",
    ".!qb",
    ".!ut",
    ".filepart",
    ".swp",
    "~",
)


def parse_types(text: str) -> frozenset[str]:
    """The extensions *text* asks for: words ("video, audio") and extensions
    ("mp4 .MOV") in any mix, separated by spaces, commas or semicolons.
    ValueError (a plain reason) when nothing usable is in it."""
    found: set[str] = set()
    for word in re.split(r"[\s,;]+", text.strip().lower()):
        if not word:
            continue
        ext = "." + word.lstrip("*").lstrip(".")
        if word in _WORDS:
            found |= _WORDS[word]
        elif re.fullmatch(r"\.[a-z0-9]{1,8}", ext) and (
            word.startswith((".", "*.")) or ext in _KNOWN
        ):
            # a bare word is an extension only when it is a known one ("mp4"), so a word
            # in another language ("bilder") is said not to be understood, not matched to nothing
            found.add(ext)
        else:
            raise ValueError(f"“{word}” isn't a kind of file or an extension")
    if not found:
        raise ValueError("choose which kinds of file to use (for example: video)")
    return frozenset(found)


def is_partial(name: str) -> bool:
    """True for a file that is hidden, a temporary file, or still being written
    (ours - "clip.part.mp4" - or a browser's, a copy tool's...)."""
    low = os.path.basename(name).lower()
    if not low or low.startswith((".", "~$")):
        return True
    stem = os.path.splitext(low)[0]
    return low.endswith(_PARTIAL) or stem.endswith(".part")


def _inside(path: str, folders: Iterable[str]) -> bool:
    here = os.path.normcase(os.path.abspath(path))
    for f in folders:
        if not f:
            continue
        top = os.path.normcase(os.path.abspath(f))
        if here == top or here.startswith(top.rstrip(os.sep) + os.sep):
            return True
    return False


def matching_files(
    folder: str,
    types: Collection[str],
    *,
    recursive: bool = False,
    skip: Iterable[str] = (),
) -> list[tuple[str, str]]:
    """(file, its folder relative to *folder*) for every file in *folder* with
    one of the extensions *types*, in name order: never hidden or half-written
    ones, nor any inside the folders *skip* (where results go, "done")."""
    skip = [s for s in skip if s]
    found: list[tuple[str, str]] = []
    for here, dirs, files in os.walk(folder):
        if not recursive:
            dirs[:] = []
        dirs[:] = sorted(
            d for d in dirs if not d.startswith(".") and not _inside(os.path.join(here, d), skip)
        )
        rel = os.path.relpath(here, folder)
        for name in sorted(files, key=str.casefold):
            path = os.path.join(here, name)
            if (
                os.path.splitext(name)[1].lower() in types
                and not is_partial(name)
                and not _inside(path, skip)
            ):
                found.append((path, "" if rel == os.curdir else rel))
    return found


# ── what each result is called ───────────────────────────────────────────────

DEFAULT_PATTERN: Final = "{name}_{tool}"
#: The words a name pattern understands.
TOKENS: Final = ("name", "tool", "n", "date", "time")
_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def slug(text: str) -> str:
    """*text* as a short file-name word: "Rotate & Flip" -> "rotate_flip"."""
    out = re.sub(r"[^\w]+", "_", text.strip().lower(), flags=re.UNICODE).strip("_")
    return out[:40] or "edited"


def check_pattern(pattern: str) -> str:
    """The pattern as kept (trimmed); ValueError with a plain reason when it can't
    name a file (an unknown {word}, a folder separator, nothing at all)."""
    pattern = pattern.strip()
    if not pattern:
        raise ValueError("the name pattern is empty")
    try:
        fields = [f for _lit, f, _spec, _conv in string.Formatter().parse(pattern) if f is not None]
    except ValueError as exc:
        raise ValueError("a { in the name pattern has no matching }") from exc
    unknown = [f for f in fields if f not in TOKENS]
    if unknown:
        raise ValueError(
            f"the name pattern has {{{unknown[0]}}}; it understands "
            + ", ".join("{" + t + "}" for t in TOKENS)
        )
    if "/" in pattern or "\\" in pattern:
        raise ValueError("the name pattern can't contain / or \\")
    return pattern


def result_stem(
    pattern: str, src: str, *, tool: str, n: int = 1, now: datetime | None = None
) -> str:
    """The name (without extension) *pattern* gives the result of *src*
    ({name} the file's own name, {tool} what was run, {n} its number in the
    batch, {date} and {time} when it was made)."""
    now = now or datetime.now()
    values = {
        "name": os.path.splitext(os.path.basename(src))[0],
        "tool": slug(tool),
        "n": f"{n:03d}",
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%H-%M-%S"),
    }
    text = check_pattern(pattern).format_map(values)
    text = _BAD_CHARS.sub("_", text).strip(" .")
    return text or values["name"]


@dataclass(frozen=True, slots=True)
class Target:
    """Where one file's result goes: into *folder*, called *name* (a file name
    the person chose) or else what *pattern* makes of it; *n* is its number."""

    src: str
    folder: str
    name: str = ""
    pattern: str = DEFAULT_PATTERN
    n: int = 1

    def plain_path(self, made_ext: str, tool: str, *, now: datetime | None = None) -> str:
        """The result's path before any number is added to keep it free."""
        if self.name:
            stem, ext = os.path.splitext(self.name)
            ext = keep_ext(ext, made_ext)
        else:
            stem = result_stem(self.pattern, self.src, tool=tool, n=self.n, now=now)
            ext = made_ext
        folder = self.folder or os.path.dirname(os.path.abspath(self.src))
        return os.path.abspath(os.path.join(folder, stem + ext))

    def path(
        self,
        made_ext: str,
        tool: str,
        *,
        taken: Collection[str] = (),
        now: datetime | None = None,
    ) -> str:
        """The result's path, given the kind of file the tool makes (*made_ext*):
        a free name - never an existing file, another result of the same run
        (*taken*, normcase'd) or the source itself."""
        path = self.plain_path(made_ext, tool, now=now)
        same = {os.path.normcase(os.path.abspath(self.src)), *taken}
        return free_name(path, same)


#: Video containers that can hold any tool's video result.
_CONTAINERS: Final = frozenset({".mp4", ".mkv", ".mov", ".m4v"})


def keep_ext(asked: str, made: str) -> str:
    """The extension a result gets when a person named it *asked* and the tool
    makes *made*: theirs when both are video files the tool's result fits in
    (mp4 / mkv / mov), else the tool's own (a GIF stays a GIF, sound stays sound)."""
    a, m = asked.lower(), made.lower()
    if a and (a == m or (a in _CONTAINERS and m in _CONTAINERS)):
        return asked
    return made or asked


# ── a job file run from the command line ─────────────────────────────────────


def plan_job(inputs: Sequence[str], output: str) -> list[Target]:
    """Where each of *inputs* goes for ``--job`` with ``--output`` *output*:
    a folder (one that exists, or ends with a slash) takes every result; a file
    name takes the one result; nothing puts each next to its source.
    ValueError with a plain reason for anything that can't work."""
    if not inputs:
        raise ValueError("the job file names no files to work on: add --input FILE")
    missing = [p for p in inputs if not os.path.isfile(p)]
    if missing:
        raise ValueError(f"no such file: {missing[0]}")
    srcs = [os.path.abspath(p) for p in inputs]
    if not output:
        return [Target(s, "", n=i + 1) for i, s in enumerate(srcs)]
    folder_given = output.endswith(("/", os.sep)) or os.path.isdir(output)
    if folder_given:
        folder = os.path.abspath(output)
        return [Target(s, folder, n=i + 1) for i, s in enumerate(srcs)]
    if len(srcs) > 1:
        raise ValueError("--output names one file, but there are several inputs: give a folder")
    out = os.path.abspath(output)
    if os.path.exists(out):
        raise ValueError(
            f"{out} already exists: choose another name (existing files are never replaced)"
        )
    if not os.path.isdir(os.path.dirname(out)):
        raise ValueError(f"the folder {os.path.dirname(out)} doesn't exist")
    if os.path.normcase(out) == os.path.normcase(srcs[0]):
        raise ValueError("the result can't be written over its source")
    return [Target(srcs[0], os.path.dirname(out), name=os.path.basename(out))]


def job_settings(state: Mapping[str, Any], files: Iterable[str]) -> dict[str, Any]:
    """A job's settings without the files it was saved with (its video, where it
    saved): those are the run's own now.  Other files it uses (a LUT, a logo) stay."""
    gone = {os.path.normcase(os.path.abspath(f)) for f in files if f}
    raw: Any = state.get("vars", {})
    values = cast("dict[str, Any]", raw) if isinstance(raw, dict) else {}
    kept: dict[str, Any] = {
        k: v
        for k, v in values.items()
        if not (isinstance(v, str) and v and os.path.normcase(os.path.abspath(v)) in gone)
    }
    return {**state, "vars": kept}


# ── watching a folder ────────────────────────────────────────────────────────

#: Seconds a new file's size must stay the same before it is used.
SETTLE: Final = 3.0
DONE_FOLDER: Final = "done"

Listing = Mapping[str, tuple[int, float]]  # path -> (size, modified)


def listing(
    folder: str, types: Collection[str], skip: Iterable[str] = ()
) -> dict[str, tuple[int, float]]:
    """The files of *folder* (not the folders inside it) that a watch would use,
    with their size and time.  Files that vanish while being read are left out."""
    out: dict[str, tuple[int, float]] = {}
    for path, _rel in matching_files(folder, types, skip=skip):
        try:
            st = os.stat(path)
        except OSError:
            continue
        out[path] = (st.st_size, st.st_mtime)
    return out


@dataclass
class _Seen:
    size: int
    mtime: float
    since: float  # when it last changed (by the watcher's clock)


@dataclass
class Watcher:
    """Which files in a watched folder are new and finished arriving.

    Each look (:meth:`update`) is given the folder's listing and the time; a
    file is ready once it has had the same, non-zero size and time for *settle*
    seconds.  A file is handed out once - unless it changes afterwards (a new
    file of the same name).  Files there when watching began are left alone
    (:meth:`start` with ``include_existing=False``), and so are the watch's own
    results (:meth:`made`), even when they are saved into the watched folder."""

    settle: float = SETTLE
    _seen: dict[str, _Seen] = field(default_factory=dict[str, _Seen])
    #: files already used (or left alone): what they were then; None = never use
    _done: dict[str, tuple[int, float] | None] = field(
        default_factory=dict[str, "tuple[int, float] | None"]
    )

    @staticmethod
    def _key(path: str) -> str:
        return os.path.normcase(os.path.abspath(path))

    def start(self, now_there: Listing, *, include_existing: bool) -> None:
        """Begin: the files *now_there* are left alone unless *include_existing*."""
        self._seen.clear()
        self._done.clear()
        if not include_existing:
            self._done.update({self._key(p): v for p, v in now_there.items()})

    def made(self, path: str) -> None:
        """*path* is a result of the watch: never a new file to use."""
        self._done[self._key(path)] = None

    def update(self, files: Listing, now: float) -> list[str]:
        """The files of *files* that are ready at *now*, in name order."""
        ready: list[str] = []
        here = {self._key(p): p for p in files}
        for key in list(self._seen):
            if key not in here:  # gone (moved away, or a copy was cancelled)
                del self._seen[key]
        for key, path in sorted(here.items()):
            now_is = files[path]
            if key in self._done and self._done[key] in (None, now_is):
                continue
            seen = self._seen.get(key)
            if seen is None or (seen.size, seen.mtime) != now_is:
                self._seen[key] = _Seen(now_is[0], now_is[1], now)
                continue
            if now_is[0] > 0 and now - seen.since >= self.settle:
                del self._seen[key]
                self._done[key] = now_is
                ready.append(path)
        return ready

    def waiting(self) -> int:
        """Files seen but not yet settled (still arriving)."""
        return len(self._seen)


def watch_skips(folder: str, out: str) -> tuple[str, ...]:
    """The folders a watch of *folder* never takes files from: its "done" folder,
    and where the results go - unless that is the watched folder itself (then the
    results are known one by one: :meth:`Watcher.made`)."""
    skips = [os.path.join(folder, DONE_FOLDER)]
    if not _inside(folder, [out]):
        skips.append(out)
    return tuple(skips)


def done_path(src: str, folder: str = "") -> str:
    """Where a processed original is moved: a "done" folder beside it (or *folder*),
    under a free name."""
    target = folder or os.path.join(os.path.dirname(os.path.abspath(src)), DONE_FOLDER)
    return free_name(os.path.join(target, os.path.basename(src)), ())


def move_to_done(src: str, folder: str = "") -> str:
    """Move *src* into its "done" folder; the new path (OSError when it can't)."""
    dest = done_path(src, folder)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    os.replace(src, dest)
    return dest


def check_folders(watched: str, out: str) -> None:
    """ValueError (a plain reason) when a watch can't start with these folders."""
    if not watched or not os.path.isdir(watched):
        raise ValueError("choose a folder to watch")
    if not out:
        raise ValueError("choose where the results go")
    if os.path.exists(out) and not os.path.isdir(out):
        raise ValueError(f"{out} is a file, not a folder")
