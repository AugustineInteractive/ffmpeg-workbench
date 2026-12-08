"""core/step_list.py - the All-in-One Builder's step list: each step's tool, its
captured commands (or Python job) and saved settings; what each step's input is
made of; joining them into FFmpeg runs; and recipes (a step list saved to use
again).  GUI-free: both windows' Builders (and custom tabs) use it; a step's
*host* is the window's own (its tool's page, set up as the step)."""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from core import ffmpeg as ff
from core import step_catalog as catalog
from core.i18n import t
from core.ops import chain

RECIPE_VERSION = 1
PREVIEW_ENCODE = chain.Encode(tuple(chain.PREVIEW))
#: Filters too ordinary to describe a step by.
_PLAIN = frozenset({"null", "anull", "setsar", "format", "setpts", "asetpts", "split", "asplit"})


@dataclass(eq=False)
class Step:
    """One step of the list."""

    kind: str
    uid: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    host: Any = None  # the window's StepHost (its tool's page)
    cmds: list[list[str]] | None = None  # the tool's commands, as a template
    run: Any = None  # or its Python job
    out_ext: str = ".mp4"
    in_path: str = ""  # the file it was set up on
    out_path: str = ""  # where its Python job writes
    state: dict[str, Any] = field(default_factory=dict[str, Any])
    sig: str = ""  # the steps before it when it was set up
    check: bool = False  # an earlier step changed since
    stale: bool = False  # set up on another video (or loaded): capture again before rendering
    problem: str = ""

    @property
    def ready(self) -> bool:
        return (self.cmds is not None or self.run is not None) and not self.stale


def decides_format(step: Step) -> bool:
    """The step makes its own kind of file (a GIF, sound): the result is that."""
    return catalog.own_format(step.kind) or step.out_ext.lower() not in chain.VIDEO_EXTS


def summary(step: Step) -> str:
    """What a step does, in a few words (or what's wrong with it)."""
    if step.problem:
        return step.problem
    if step.stale:
        return t("builder.will_update")
    if step.run is not None:
        return t("builder.own_job")
    shown = [n for n in chain.filter_names(step.cmds or []) if n not in _PLAIN]
    return (
        ", ".join(shown[:6]) + (" …" if len(shown) > 6 else "")
        if shown
        else t("builder.no_filters")
    )


class StepList:
    """The steps, for the video *src()* (its facts *info()*), working in *workdir*."""

    def __init__(
        self, src: Callable[[], str], info: Callable[[], ff.MediaInfo | None], workdir: str
    ) -> None:
        self._src = src
        self._info = info
        self.workdir = workdir
        self.steps: list[Step] = []

    def sig(self, index: int) -> str:
        """What step *index*'s input is made of: the video and the steps before it."""
        h = hashlib.sha1(self._src().encode())
        for s in self.steps[:index]:
            h.update(
                json.dumps(s.cmds).encode()
                if s.cmds is not None
                else f"{s.kind}:{s.uid}:{s.state}".encode()
            )
        return h.hexdigest()[:12]

    def flag_later(self) -> None:
        """Steps whose input changed since they were set up: positions and times
        may need a look (and a Python job must be captured again)."""
        for i, s in enumerate(self.steps):
            if s.sig and s.sig != self.sig(i):
                if catalog.placed(s.kind):
                    s.check = True
                if s.run is not None:
                    s.stale = True

    def has_audio(self) -> bool:
        info = self._info()
        return bool(info and info.has_audio)

    def plan(
        self,
        steps: list[Step],
        src: str,
        out: str,
        encode: chain.Encode,
        has_audio: bool,
        alone: set[int],
    ) -> list[chain.Pass]:
        """*steps* on *src* joined into as few FFmpeg runs as they can be
        (*alone*: steps that must run on their own)."""
        plan_steps = [
            chain.Step(
                catalog.name(s.kind),
                s.cmds,
                run=s.run,
                out_ext=s.out_ext,
                in_path=s.in_path,
                out_path=s.out_path,
                alone=i in alone or catalog.alone(s.kind),
                own_format=catalog.own_format(s.kind),
            )
            for i, s in enumerate(steps)
        ]
        info = self._info()
        alpha = bool(info and info.video and "a" in (info.video.pix_fmt or "").replace("yuv", ""))
        return chain.plan(
            plan_steps,
            src,
            out,
            final=encode,
            has_audio=has_audio,
            workdir=self.workdir,
            alpha=alpha,
        )

    def move(self, step: Step, by: int) -> bool:
        i = self.steps.index(step)
        j = i + by
        if not 0 <= j < len(self.steps):
            return False
        self.steps[i], self.steps[j] = self.steps[j], self.steps[i]
        self.flag_later()
        return True

    def copy(self, step: Step) -> None:
        i = self.steps.index(step)
        twin = Step(step.kind, cmds=[list(c) for c in step.cmds] if step.cmds else None, out_ext=step.out_ext,
                    state=json.loads(json.dumps(step.state)), stale=step.run is not None or step.stale)  # fmt: skip
        self.steps.insert(i + 1, twin)
        self.flag_later()
        if catalog.placed(step.kind):
            twin.check = True

    def remove(self, step: Step) -> None:
        if step.host is not None:
            step.host.destroy()
        self.steps.remove(step)
        self.flag_later()

    def drop_windows(self) -> None:
        for s in self.steps:
            if s.host is not None:
                s.host.destroy()

    def moved_python(self, i: int, s: Step) -> bool:
        """A Python job reads the file it was set up on: the video for a first
        step, its own linked input for the others - moved, it must be set up again."""
        if s.run is None:
            return False
        first = os.path.abspath(s.in_path) == os.path.abspath(self._src())
        return first != (i == 0)


def recipe_data(steps: list[Step], src: str, codec: str) -> dict[str, Any]:
    """A step list as a recipe file's contents."""
    return {
        "recipe": "ffmpeg-workbench all-in-one",
        "version": RECIPE_VERSION,
        "video": os.path.basename(src),
        "video_id": _video_id(src),
        "codec": codec,
        "steps": [
            {
                "kind": s.kind,
                "state": s.state,
                "cmds": s.cmds,
                "out_ext": s.out_ext,
                "python": s.run is not None,
            }
            for s in steps
        ],
    }


def steps_from_recipe(data: dict[str, Any], src: str) -> list[Step]:
    """The steps of a recipe; set up again from their settings before rendering
    unless the recipe was made on this very video (and they are FFmpeg commands)."""
    if data.get("version") != RECIPE_VERSION or not isinstance(data.get("steps"), list):
        raise ValueError("not a recipe")
    same = bool(src) and data.get("video_id") == _video_id(src)
    out: list[Step] = []
    for item in data["steps"]:
        kind = str(item["kind"])
        if not catalog.known(kind):
            raise ValueError(f"unknown step {kind!r}")
        cmds = item.get("cmds")
        step = Step(kind, cmds=[[str(a) for a in c] for c in cmds] if cmds else None,
                    out_ext=str(item.get("out_ext") or ".mp4"), state=dict(item.get("state") or {}))  # fmt: skip
        step.stale = not same or bool(item.get("python")) or step.cmds is None
        if not same and catalog.one_video(kind):
            step.problem = t("builder.set_up_again")
        out.append(step)
    return out


def _video_id(path: str) -> str:
    """The same video, wherever it is: its name and size."""
    if not path or not os.path.isfile(path):
        return ""
    return f"{os.path.basename(path)}|{os.path.getsize(path)}"
