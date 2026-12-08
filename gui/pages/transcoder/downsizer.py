"""gui/pages/transcoder/downsizer.py - Universal Downsizer

Make any video fit a file-size limit (Discord, email, upload caps...) at the
best quality that fits.

* The bitrate budget comes from the target size and the length (with a
  margin for the container); audio gets a share that suits the budget.
* Resolution and frame rate are lowered only as far as needed - judged by
  bits per pixel for the chosen codec - and only when allowed.
* "Best quality" encodes two-pass on the CPU (accurate size); "Fast" uses the
  GPU encoder when there is one.  If the file still comes out over the
  limit it is re-encoded at a lower bitrate automatically, so the result is
  never over the limit.
* HDR sources are tone-mapped to SDR for H.264 (and kept HDR for HEVC/AV1).
* Optional start/end trim for clips that are too long to fit nicely - or a
  split into back-to-back parts that each fit the limit.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import TYPE_CHECKING

from PySide6.QtCore import Property, Signal

from core import ffmpeg as ff
from core import ui
from core.i18n import Choices, Labels, t, t_or
from core.ops.downsizer import Goal, Plan, encode_parts, part_names, plan, split_plan
from core.ops.shared import Steps
from core.outputs import free_name
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.time_fields import Span
from gui.kit.var import BooleanVar, StringVar

if TYPE_CHECKING:
    from core.queue_manager import TaskContext

TARGETS = Choices(
    "downsizer.targets",
    dict(
        [
            ("8 MB", 8),
            ("10 MB - Discord", 10),
            ("18 MB - safe for email", 18),
            ("25 MB", 25),
            ("50 MB - Discord Nitro Basic", 50),
            ("100 MB", 100),
            ("500 MB - Discord Nitro", 500),
            ("Custom size", 0),
        ]
    ),
)
CODECS = Labels(
    "downsizer.codecs",
    {
        "h264": "H.264 - plays everywhere (recommended)",
        "hevc": "HEVC (H.265) - smaller, newer devices",
        "av1": "AV1 - smallest, newest devices",
    },
)
AUDIO_MODES = Labels(
    "downsizer.audio_modes",
    {
        "auto": "Re-encode to fit (AAC)",
        "copy": "Keep the original audio",
        "none": "Remove the audio",
    },
)


class UniversalDownsizerPage(Page):
    TOOL = ToolId.UNIVERSAL_DOWNSIZER

    shownChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._info: ff.MediaInfo | None = None
        self._job: str | None = None
        self._about = ""
        self._plan_text = ""
        self._plan_warn = False
        self.src_row = FileBox(on_change=self._source_changed, describe=False)
        self._src_var = self.src_row.var
        self.target_var = StringVar(list(TARGETS)[1])
        self._target_mb = StringVar("10")
        self.codec_var = StringVar(CODECS["h264"])
        self.speed_var = StringVar("quality")
        self.audio_var = StringVar(AUDIO_MODES["auto"])
        self._allow_res = BooleanVar(True)
        self._allow_fps = BooleanVar(True)
        self._split = BooleanVar(False)
        self.trim = Span(
            start="",
            end_hint=t_or(
                "hint.optional_leave_empty_for_the_whole_video",
                "(optional - leave empty for the whole video)",
            ),
            source=lambda: self.src_row.path,
            on_change=self._changed,
        )
        self.out_row = SaveBox(
            suggest=lambda: self.suggest_output(self.src_row.path, "small", ".mp4")
        )
        self._out_var = self.out_row.var
        for var in (
            self.target_var,
            self._target_mb,
            self.codec_var,
            self.speed_var,
            self.audio_var,
            self._allow_res,
            self._allow_fps,
            self._split,
        ):
            var.trace_add("write", lambda *_: self._changed())
        self.main_action = self._start_render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_targets(self) -> list[str]:
        return list(TARGETS)

    def _g_codecs(self) -> list[str]:
        return list(CODECS.values())

    def _g_audio(self) -> list[str]:
        return list(AUDIO_MODES.values())

    def _g_about(self) -> str:
        return self._about

    def _g_plan(self) -> str:
        return self._plan_text

    def _g_warn(self) -> bool:
        return self._plan_warn

    targetChoices = Property("QVariantList", _g_targets, constant=True)  # type: ignore[assignment]
    codecChoices = Property("QVariantList", _g_codecs, constant=True)  # type: ignore[assignment]
    audioChoices = Property("QVariantList", _g_audio, constant=True)  # type: ignore[assignment]
    about = Property(str, _g_about, notify=shownChanged)  # type: ignore[assignment]
    planText = Property(str, _g_plan, notify=shownChanged)  # type: ignore[assignment]
    planWarn = Property(bool, _g_warn, notify=shownChanged)  # type: ignore[assignment]

    def custom_size(self) -> bool:
        return TARGETS.get(self.target_var.get(), 0) == 0

    # ── State ─────────────────────────────────────────────────────────
    @staticmethod
    def _key(table: Mapping[str, str], var: StringVar, default: str) -> str:
        return next((k for k, v in table.items() if v == var.get()), default)

    def _target_bytes(self) -> int:
        mb = TARGETS.get(self.target_var.get(), 0)
        if not mb:
            mb = common.number(self._target_mb.get(), t("downsizer.size_limit_2"), 0.1, 100000)
        return int(mb * 1_000_000)  # decimal MB: also fits limits counted in MiB

    def _trim(self, info: ff.MediaInfo) -> tuple[float, float]:
        a, end = self.trim.span(info.duration)
        b = info.duration if end is None else end
        if b - a < 0.5:
            raise ValueError("The trimmed part must be at least half a second long.")
        return a, b

    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        info = self._info
        if info is None or not info.has_video:
            self._about = ""
        else:
            v = info.require_video()
            size_mb = os.path.getsize(path) / 1e6 if os.path.isfile(path) else 0
            hdr = "  HDR" if v.is_hdr else ""
            self._about = t(
                "downsizer.duration_width_height_fps_3g_fps_codec",
                duration=ff.format_time(info.duration),
                width=v.width,
                height=v.height,
                fps=v.fps,
                codec=v.codec,
                hdr=hdr,
                size_mb=size_mb,
            )
        self.shownChanged.emit()
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "small", ".mp4"))
        self._changed()

    def _plan(self) -> tuple[Plan, tuple[float, float], int]:
        """(the plan for one part, the span used, how many parts)."""
        info = self._info
        if info is None or not info.has_video:
            raise ValueError("Choose a video first.")
        a, b = self._trim(info)
        codec = self._key(CODECS, self.codec_var, "h264")
        audio_mode = self._key(AUDIO_MODES, self.audio_var, "auto")
        src_kbps = int((info.require_audio().bit_rate or 0) / 1000) if info.has_audio else 0
        goal = Goal(
            self._target_bytes(),
            codec=codec,
            audio_mode=audio_mode,
            allow_res=self._allow_res.get(),
            allow_fps=self._allow_fps.get(),
        )
        size = common.even_size(info)
        fps = info.require_video().fps
        if self._split.get():
            parts, p = split_plan(
                goal, b - a, size, fps, has_audio=info.has_audio, audio_src_kbps=src_kbps
            )
            return p, (a, b), parts
        p = plan(goal, b - a, size, fps, has_audio=info.has_audio, audio_src_kbps=src_kbps)
        return p, (a, b), 1

    def _changed(self) -> None:
        if self._job is not None:
            ui.after_cancel(self._job)
        self._job = self.after(150, self._show_plan)

    def _say(self, text: str, warn: bool = False) -> None:
        self._plan_text, self._plan_warn = text, warn
        self.shownChanged.emit()

    def _show_plan(self) -> None:
        self._job = None
        if self._info is None:
            self._say("")
            return
        try:
            p, (a, b), parts = self._plan()
        except ValueError as exc:
            self._say(str(exc), warn=True)
            return
        cur = os.path.getsize(self.src_row.path) if os.path.isfile(self.src_row.path) else 0
        if cur and cur <= self._target_bytes() and (a, b) == (0.0, self._info.duration):
            msg = "The file is already under this size - it will still be re-encoded."
        else:
            audio = (
                f" + audio {p.audio_kbps} kb/s{' mono' if p.mono else ''}" if p.audio_kbps else ""
            )
            msg = (
                f"Plan: {p.width}×{p.height} at {p.fps:.3g} fps, video {p.video_kbps:,} kb/s{audio}"
                + ("\n" + "\n".join(p.notes) if p.notes else "")
            )
        if parts > 1:
            msg = (
                t(
                    "downsizer.split_into_parts",
                    parts=parts,
                    length=ff.format_time((b - a) / parts, ms=False),
                )
                + "\n"
                + msg
            )
        self._say(msg)

    # ── Render ────────────────────────────────────────────────────────
    def _start_render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        self._info = info
        try:
            p, (start, end), parts = self._plan()
            target = self._target_bytes()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        out = self.out_row.path or self.suggest_output(src, "small", ".mp4")
        if not out.lower().endswith((".mp4", ".mkv", ".mov")):
            out = os.path.splitext(out)[0] + ".mp4"
        out = self.confirm_output(out, [src], default_ext=".mp4")
        if not out:
            return
        self.out_row.set(out)
        finals = self._part_names(out, parts, src)
        fast = self.speed_var.get() == "fast"
        self.log_line(
            t(
                "downsizer.target_target_g_mb_width_height_fps",
                target=target / 1e6,
                width=p.width,
                height=p.height,
                fps=p.fps,
                video_kbps=p.video_kbps,
                audio_kbps=p.audio_kbps,
            )
        )
        for note in p.notes:
            self.log_line("  " + note)
        if parts > 1:
            self.log_line(t("downsizer.split_log", parts=parts))

        def work(_p: object, _c: object, ctx: TaskContext) -> int:
            def runner(cmd: list[str], duration: float, lo: float, hi: float) -> None:
                ctx.span(lo, hi).run(cmd, duration=duration)

            steps = Steps(runner, ctx.log, ctx.tempdir())
            outs = [ctx.output(f) for f in finals]
            return encode_parts(src, outs, info, p, steps, fast=fast, start=start, end=end)

        common.queue_job(
            self,
            common.Job(
                name="Downsizer", out=finals[0], work=work, duration=end - start, inputs=[src]
            ),
        )

    @staticmethod
    def _part_names(out: str, parts: int, src: str) -> list[str]:
        """Where each part goes: *out* for a single file; for parts, "name_part1.mp4"...
        none of them over an existing file or the source."""
        names = part_names(out, parts)
        if parts <= 1:
            return names
        taken = {os.path.normcase(os.path.abspath(src))}
        finals: list[str] = []
        for name in names:
            finals.append(free_name(name, taken))
            taken.add(os.path.normcase(finals[-1]))
        return finals
