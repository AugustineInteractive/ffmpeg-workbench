"""
core/user_presets.py - settings people save themselves: their own presets
for any tool, and job files.

A *preset* is a tool's settings under a name the person chose ("Under 3 MB,
no sound"), kept for good in ``my_presets.json`` in the settings folder, in
the order the person put them (the first is the one a tool starts with when
a person asks for it).  A *job file* is the same settings plus the files to
work on and where the result goes, in a file of its own: it can be opened
again in the app or run from the command line (``--job file.ffwjob``).

Both store a tool's settings the way the All-in-One Builder does (every
setting of the page by name, plus any extra state a tool keeps elsewhere),
so a preset saved today still loads after an update that moves a setting
(pages map old names with ``RECIPE_KEYS``).  Files the settings happened to
point at - the video, where it was saved - are never part of a preset.

This file stays GUI-free; tabs/kit/my_presets.py is the menu on every page.
"""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final, cast

from core import paths

logger = logging.getLogger("crossfader.user_presets")

FILE_NAME: Final = "my_presets.json"
VERSION: Final = 1
#: What a job file says it is (so any other JSON is turned away politely).
JOB_KIND: Final = "ffmpeg-workbench-job"
JOB_EXT: Final = ".ffwjob"
#: The longest name a preset may have.
MAX_NAME: Final = 80

Settings = dict[str, Any]


@dataclass
class Preset:
    name: str
    settings: Settings = field(default_factory=lambda: cast("Settings", {}))

    def to_json(self) -> dict[str, Any]:
        return {"name": self.name, "settings": self.settings}

    @staticmethod
    def from_json(data: Mapping[str, Any]) -> Preset | None:
        name = clean_name(str(data.get("name", "")))
        settings: Any = data.get("settings")
        if not name or not isinstance(settings, dict):
            return None
        return Preset(name, normalise(cast("Settings", settings)))


# ── what a preset keeps ──────────────────────────────────────────────────────


def looks_like_file(value: object) -> bool:
    """True for a value that is a file or folder (a path), which presets leave out."""
    if not isinstance(value, str) or not value.strip():
        return False
    text = value.strip()
    if text.startswith(("http://", "https://")):
        return True
    has_sep = os.sep in text or "/" in text or (len(text) > 2 and text[1:3] == ":\\")
    return has_sep and (bool(os.path.splitext(text)[1]) or os.path.isabs(text))


def normalise(state: Mapping[str, Any]) -> Settings:
    """A page's settings *state* ({"vars": {...}, "extra": {...}}) with only plain values kept."""
    raw_vars: Any = state.get("vars", {})
    values: dict[str, str | int | float] = {}
    if isinstance(raw_vars, dict):
        for k, v in cast("dict[Any, Any]", raw_vars).items():
            if isinstance(k, str) and isinstance(v, (str, int, float)) and not isinstance(v, bool):
                values[k] = v
            elif isinstance(k, str) and isinstance(v, bool):
                values[k] = int(v)
    extra: Any = state.get("extra", {})
    return {
        "vars": values,
        "extra": cast("dict[str, Any]", extra) if isinstance(extra, dict) else {},
    }


def without_files(settings: Mapping[str, Any]) -> Settings:
    """*settings* without the files it happened to point at (the video, the output)."""
    out = normalise(settings)
    out["vars"] = {k: v for k, v in out["vars"].items() if not looks_like_file(v)}
    return out


def clean_name(name: str) -> str:
    """A preset name as kept: one line, no surrounding spaces, not too long."""
    return " ".join(name.split())[:MAX_NAME]


# ── keeping presets ──────────────────────────────────────────────────────────


def store_path() -> str:
    return os.path.join(paths.config_dir(), FILE_NAME)


def _read(path: str) -> dict[str, list[Preset]]:
    try:
        with open(path, encoding="utf-8") as fh:
            data: Any = json.load(fh)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        logger.warning("my presets: %s could not be read: %s", path, exc)
        return {}
    tools: Any = cast("dict[str, Any]", data).get("tools", {}) if isinstance(data, dict) else {}
    out: dict[str, list[Preset]] = {}
    pairs: list[tuple[object, object]] = (
        list(cast("dict[object, object]", tools).items()) if isinstance(tools, dict) else []
    )
    for tool, items in pairs:
        if not isinstance(tool, str) or not isinstance(items, list):
            continue
        seen: set[str] = set()
        kept: list[Preset] = []
        for item in cast("list[Any]", items):
            preset = (
                Preset.from_json(cast("dict[str, Any]", item)) if isinstance(item, dict) else None
            )
            if preset is not None and preset.name.casefold() not in seen:
                seen.add(preset.name.casefold())
                kept.append(preset)
        if kept:
            out[tool] = kept
    return out


def _write(store: Mapping[str, Sequence[Preset]], path: str) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(
            {
                "version": VERSION,
                "tools": {t: [p.to_json() for p in ps] for t, ps in store.items() if ps},
            },
            fh,
            ensure_ascii=False,
            indent=1,
        )
    os.replace(tmp, path)


def presets(tool: str, path: str | None = None) -> list[Preset]:
    """*tool*'s own presets, in the person's order."""
    return list(_read(path or store_path()).get(tool, []))


def names(tool: str, path: str | None = None) -> list[str]:
    return [p.name for p in presets(tool, path)]


def find(tool: str, name: str, path: str | None = None) -> Preset | None:
    want = clean_name(name).casefold()
    return next((p for p in presets(tool, path) if p.name.casefold() == want), None)


def save(tool: str, name: str, settings: Mapping[str, Any], path: str | None = None) -> Preset:
    """Keep *settings* as *tool*'s preset *name* (replacing one of that name in its
    place, else added at the end).  ValueError for an empty name."""
    name = clean_name(name)
    if not name:
        raise ValueError("a preset needs a name")
    path = path or store_path()
    store = _read(path)
    items = store.setdefault(tool, [])
    preset = Preset(name, without_files(settings))
    for i, old in enumerate(items):
        if old.name.casefold() == name.casefold():
            items[i] = preset
            break
    else:
        items.append(preset)
    _write(store, path)
    return preset


def rename(tool: str, old: str, new: str, path: str | None = None) -> None:
    """Rename a preset (ValueError when *new* is empty or taken by another)."""
    new = clean_name(new)
    if not new:
        raise ValueError("a preset needs a name")
    path = path or store_path()
    store = _read(path)
    items = store.get(tool, [])
    if any(p.name.casefold() == new.casefold() and p.name != old for p in items):
        raise ValueError("name taken")
    for p in items:
        if p.name == old:
            p.name = new
    _write(store, path)


def delete(tool: str, name: str, path: str | None = None) -> None:
    path = path or store_path()
    store = _read(path)
    store[tool] = [p for p in store.get(tool, []) if p.name != name]
    _write(store, path)


def reorder(tool: str, order: Sequence[str], path: str | None = None) -> None:
    """Put *tool*'s presets in *order* (names); any left out keep their place at the end."""
    path = path or store_path()
    store = _read(path)
    items = store.get(tool, [])
    by_name = {p.name: p for p in items}
    first = [by_name.pop(n) for n in order if n in by_name]
    store[tool] = first + [p for p in items if p.name in by_name]
    _write(store, path)


# ── job files ────────────────────────────────────────────────────────────────


@dataclass
class Job:
    """A tool's settings and the files to use them on: what a job file holds."""

    tool: str
    settings: Settings
    inputs: list[str] = field(default_factory=lambda: cast("list[str]", []))
    output: str = ""
    name: str = ""

    def to_json(self) -> dict[str, Any]:
        return {
            "kind": JOB_KIND,
            "version": VERSION,
            "tool": self.tool,
            "name": self.name,
            "inputs": list(self.inputs),
            "output": self.output,
            "settings": self.settings,
        }


def job_text(job: Job) -> str:
    return json.dumps(job.to_json(), ensure_ascii=False, indent=1) + "\n"


def write_job(job: Job, path: str) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(job_text(job))
    os.replace(tmp, path)


def parse_job(text: str) -> Job:
    """The job in *text* (ValueError, with a plain reason, when it isn't one)."""
    try:
        data: Any = json.loads(text)
    except ValueError as exc:
        raise ValueError("not a job file (it isn't JSON)") from exc
    if not isinstance(data, dict) or cast("dict[str, Any]", data).get("kind") != JOB_KIND:
        raise ValueError("not a job file")
    d = cast("dict[str, Any]", data)
    tool = d.get("tool")
    if not isinstance(tool, str) or not tool:
        raise ValueError("the job file names no tool")
    raw_inputs: Any = d.get("inputs", [])
    inputs = [str(p) for p in cast("list[Any]", raw_inputs)] if isinstance(raw_inputs, list) else []
    settings: Any = d.get("settings", {})
    return Job(
        tool=tool,
        settings=normalise(cast("Settings", settings) if isinstance(settings, dict) else {}),
        inputs=inputs,
        output=str(d.get("output", "") or ""),
        name=str(d.get("name", "") or ""),
    )


def read_job(path: str) -> Job:
    with open(path, encoding="utf-8") as fh:
        return parse_job(fh.read())
