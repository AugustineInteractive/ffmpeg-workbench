"""gui/pages/cutting/side_by_side.py - Side-by-Side

Comparison and reaction layouts from 2-4 clips: side by side, stacked,
2x2 grid, or a before/after wipe (fixed or sweeping).  Each clip is fitted
(or cropped) into its cell, optional labels and divider, audio from either
clip or a mix, and the length follows the shortest or longest clip - with
shorter clips looping or holding their last frame.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from PySide6.QtCore import Property

from core import ffmpeg as ff
from core.i18n import Labels, t
from core.ops.shared import frame_rate
from core.ops.side_by_side import Arrangement, Clip, build_graph, labels_script, sbs_cmd
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.time_fields import Moment
from gui.kit.var import BooleanVar, DoubleVar, StringVar

LAYOUTS = Labels(
    "side_by_side.layouts",
    {
        "side": "Side by side",
        "stack": "Stacked (top / bottom)",
        "grid": "2×2 grid",
        "wipe": "Before / after wipe",
    },
)
SIZES = {
    "1920×1080": (1920, 1080),
    "3840×2160": (3840, 2160),
    "1280×720": (1280, 720),
    "1080×1920 (vertical)": (1080, 1920),
    "1080×1080": (1080, 1080),
}
AUDIO = Labels(
    "side_by_side.audio",
    {
        "0": "Audio from clip 1",
        "1": "Audio from clip 2",
        "mix": "Mix all clips",
        "none": "No audio",
    },
)
LENGTH = Labels(
    "side_by_side.length",
    {
        "shortest": "Stop when the shortest clip ends",
        "loop": "Run to the longest - loop shorter clips",
        "hold": "Run to the longest - hold shorter clips' last frame",
    },
)
SPEEDS = ["0.25", "0.5", "0.75", "1.0", "1.25", "1.5", "2.0"]


class SideBySidePage(Page):
    TOOL = ToolId.SIDE_BY_SIDE

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self.rows: list[FileBox] = []
        self.label_vars: list[StringVar] = []
        self.speed_vars: list[StringVar] = []
        self.starts: list[Moment] = []
        for i in range(4):
            box = FileBox(self.src_var if i == 0 else None)
            self.rows.append(box)
            self.label_vars.append(StringVar(("Before", "After", "", "")[i]))
            self.speed_vars.append(StringVar("1.0"))
            self.starts.append(Moment("0", source=self._path_of(box)))
        self.layout_var = StringVar(LAYOUTS["side"])
        self.size_var = StringVar("1920×1080")
        self.fill_var = BooleanVar(False)
        self.divider_var = BooleanVar(True)
        self.labels_on = BooleanVar(True)
        self.wipe_pos = DoubleVar(0.5)
        self.wipe_period = StringVar("0")
        self.audio_var = StringVar(AUDIO["0"])
        self.length_var = StringVar(LENGTH["shortest"])
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9"))
        self.out_row = SaveBox(suggest=self._suggest)
        self.rows[0].var.trace_add("write", lambda *_: self._first_changed())
        self.main_action = self._render

    @staticmethod
    def _path_of(box: FileBox) -> Any:
        def path() -> str:
            return box.path

        return path

    def _suggest(self) -> str:
        return self.suggest_output(self.rows[0].path, "side_by_side")

    def _first_changed(self) -> None:
        if self.rows[0].path and os.path.isfile(self.rows[0].path) and not self.out_row.path:
            self.out_row.set(self._suggest())

    def load_file(self, path: str) -> bool:
        """A file dropped on the page: the first empty clip takes it."""
        box = next((b for b in self.rows if not b.path), self.rows[0])
        box.set(path)
        box.flush()
        return True

    # ── what the QML shows ──────────────────────────────────────────────────
    def _g_clips(self) -> list[dict[str, Any]]:
        return [
            {
                "box": self.rows[i],
                "title": t(
                    "side_by_side.clip_i_value", i=i + 1, value="" if i < 2 else " (grid)"
                ).rstrip(":："),
                "label": self.label_vars[i],
                "speed": self.speed_vars[i],
                "start": self.starts[i],
                "grid": i >= 2,
            }
            for i in range(4)
        ]

    clips = Property("QVariantList", _g_clips, constant=True)  # type: ignore[assignment]
    layoutChoices = Property("QVariantList", lambda _s: list(LAYOUTS.values()), constant=True)  # type: ignore[assignment]
    sizeChoices = Property("QVariantList", lambda _s: list(SIZES), constant=True)  # type: ignore[assignment]
    audioChoices = Property("QVariantList", lambda _s: list(AUDIO.values()), constant=True)  # type: ignore[assignment]
    lengthChoices = Property("QVariantList", lambda _s: list(LENGTH.values()), constant=True)  # type: ignore[assignment]
    speedChoices = Property("QVariantList", lambda _s: SPEEDS, constant=True)  # type: ignore[assignment]

    def _g_codes(self) -> dict[str, str]:
        return {v: k for k, v in LAYOUTS.items()}

    layoutCodes = Property("QVariantMap", _g_codes, constant=True)  # type: ignore[assignment]

    # ────────────────────────────────────────────────────────────────────────
    @staticmethod
    def _key(table: Mapping[str, str], var: StringVar, default: str) -> str:
        return next((k for k, v in table.items() if v == var.get()), default)

    def _clips(self, layout: str) -> list[Clip] | None:
        """The clips to show (two, or up to four in a grid); None after saying what's wrong."""
        clips: list[Clip] = []
        for i, fr in enumerate(self.rows[: 4 if layout == "grid" else 2]):
            path = fr.path
            if not path and layout == "grid" and i >= 2:
                continue
            info = common.check_source(self, path, what=t("side_by_side.clip_n", i=i + 1))
            if info is None:
                return None
            try:
                speed = common.number(
                    self.speed_vars[i].get(), t("side_by_side.clip_i_speed", i=i + 1), 0.1, 4
                )
                start = self.starts[i].seconds(0.0, t("side_by_side.clip_i_from", i=i + 1)) or 0.0
            except ValueError as exc:
                dialogs.showwarning(t("common.warning"), str(exc))
                return None
            if start >= info.duration - 0.1:
                dialogs.showwarning(
                    t("common.warning"), t("side_by_side.starts_after_end", i=i + 1)
                )
                return None
            label = self.label_vars[i].get()
            clips.append(Clip(path, info.duration, info.has_audio, label, speed, start))
        return clips

    def _arrangement(
        self, layout: str, size: tuple[int, int], fps: str, period: float
    ) -> Arrangement:
        return Arrangement(
            layout=layout,
            width=size[0],
            height=size[1],
            fps=fps,
            fill=self.fill_var.get(),
            audio=self._key(AUDIO, self.audio_var, "0"),
            length=self._key(LENGTH, self.length_var, "shortest"),
            wipe_pos=float(self.wipe_pos.get()),
            wipe_period=period,
            divider=self.divider_var.get(),
            labels_ass=None,
        )

    def _render(self) -> None:
        layout = self._key(LAYOUTS, self.layout_var, "side")
        clips = self._clips(layout)
        if clips is None:
            return
        labels = [c.label for c in clips]
        try:
            period = common.number(self.wipe_period.get() or "0", t("side_by_side.sweep"), 0, 600)
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        w, h = SIZES.get(self.size_var.get(), (1920, 1080))
        fps = frame_rate(ff.probe(clips[0].path))
        out = common.output_for(
            self, self.out_row, clips[0].path, "side_by_side", inputs=[c.path for c in clips[1:]]
        )
        if not out:
            return
        arrangement = self._arrangement(layout, (w, h), fps, period)
        longest = max(c.length for c in clips)
        from core.paths import temp_dir

        work = temp_dir("sbs_")
        if self.labels_on.get() and any(lbl.strip() for lbl in labels):
            ass = labels_script(layout, labels, w, h, longest).write(
                os.path.join(work, "labels.ass")
            )
            arrangement = replace(arrangement, labels_ass=ass)
        graph, total, has_audio = build_graph(clips, arrangement)
        container = common.container_of(out)
        venc = self.encoder.video_encode(container)
        loop_to = longest if arrangement.length == "loop" else None
        cmd = sbs_cmd(clips, graph, venc, container, total, out, audio=has_audio, loop_to=loop_to)

        def done(rc: int) -> None:
            shutil.rmtree(work, ignore_errors=True)
            self.show_result(rc, out)

        self.log_line(f"{LAYOUTS[layout]} · {w}×{h} · {ff.format_time(total)}")
        self.run_ffmpeg(
            cmd,
            on_done=done,
            duration=total,
            output=out,
            inputs=[c.path for c in clips],
            name="Side-by-Side",
        )
