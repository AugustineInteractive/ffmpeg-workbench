"""gui/pages/cutting/reverser.py - Video Reverser

Play a clip backwards, reverse just a section, or make boomerang / ping-pong
loops.  Works on clips of any length: FFmpeg's reverse filter has to hold
every frame in memory, so long clips are reversed in chunks sized to stay
within a memory budget, and the chunks are joined losslessly in reverse
order (audio is reversed the same way and encoded once at the end).
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Property

from core import ffmpeg as ff
from core.i18n import Labels, t
from core.ops import reverse as rv
from core.ops.shared import frame_rate
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.preview import Preview
from gui.kit.time_fields import Span
from gui.kit.var import BooleanVar, StringVar

MODE_NAMES = Labels(
    "reverser.modes",
    {
        "full": "Reverse the whole clip",
        "range": "Reverse one section",
        "boomerang": "Boomerang",
        "pingpong": "Ping-pong loop",
    },
)
MODE_BLURBS = Labels(
    "reverser.mode_blurbs",
    {
        "full": "The entire video plays backwards.",
        "range": "Only the chosen part plays backwards; the rest is untouched.",
        "boomerang": "Forwards, then backwards (Instagram style).",
        "pingpong": "Forwards and backwards, repeated.",
    },
)


def modes() -> list[tuple[str, str, str]]:
    """(code, name, what it does) for each mode, in the language in force."""
    return [(k, MODE_NAMES[k], MODE_BLURBS[k]) for k in MODE_NAMES]


class ReverserPage(Page):
    TOOL = ToolId.VIDEO_REVERSER

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self.preview = Preview()
        self.mode_var = StringVar("full")
        self.section = Span(
            end_hint=t("hint.empty_end"),
            source=self._source,
            here=self._here,
        )
        self.repeat_var = StringVar("3")
        self.audio_var = BooleanVar(True)
        self.speed_var = StringVar("1")
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1"))
        self.out_row = SaveBox(suggest=self._suggest)
        self.main_action = self._render

    def _source(self) -> str:
        return self.src_row.path

    def _here(self) -> float:
        return self.preview.position

    def _suggest(self) -> str:
        return self.suggest_output(self.src_row.path, "reversed")

    def _g_modes(self) -> list[dict[str, Any]]:
        return [{"value": k, "text": name, "blurb": blurb} for k, name, blurb in modes()]

    modeChoices = Property("QVariantList", _g_modes, constant=True)  # type: ignore[assignment]

    def _source_changed(self, path: str) -> None:
        self.preview.load(path)
        if not self.out_row.path:
            self.out_row.set(self._suggest())

    def _section(self, info: ff.MediaInfo) -> tuple[float, float, int, float] | None:
        """(start, end, repeats, backwards speed) from the fields; None after
        saying what's wrong."""
        dur, mode = info.duration, self.mode_var.get()
        try:
            start, end_or_none = self.section.span() if mode != "full" else (0.0, None)
            end = dur if end_or_none is None else end_or_none
            repeats = int(
                common.number(self.repeat_var.get() or "1", t("reverser.repeats_2"), 1, 50)
            )
            speed = common.number(
                self.speed_var.get() or "1", t("reverser.backwards_speed_name"), 0.25, 4
            )
            if not 0 <= start < end <= dur + 0.05:
                raise ValueError(t("reverser.section_outside"))
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return None
        return start, min(end, dur), repeats, speed

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        section = self._section(info) if info is not None else None
        if info is None or section is None:
            return
        start, end, repeats, speed = section
        mode = self.mode_var.get()
        out = common.output_for(self, self.out_row, src, "reversed")
        if not out:
            return
        w, h = common.even_size(info)
        chunk = rv.chunk_seconds(w, h, info.require_video().fps or 30.0)
        pieces = rv.plan(mode, info.duration, start, end, repeats)
        container = common.container_of(out)
        venc = self.encoder.video_encode(container)
        total = rv.output_length(pieces, speed)
        job = rv.ReverseJob(
            src=src,
            pieces=pieces,
            chunk=chunk,
            norm=rv.normalise(w, h, venc),
            venc=venc,
            container=container,
            audio=self.audio_var.get() and info.has_audio,
            total=total,
            speed=speed,
            rate=frame_rate(info),
        )
        n_chunks = sum(len(rv.reverse_chunks(a, b, chunk)) for k, a, b in pieces if k == "rev")
        self.log_line(
            t(
                "reverser.value_total_reversed_in_n_chunks_chunk",
                value=MODE_NAMES[mode],
                total=ff.format_time(total),
                n_chunks=n_chunks,
                chunk=chunk,
            )
        )
        common.queue_job(
            self, common.Job(name="Reverser", out=out, work=job.run, duration=total, inputs=[src])
        )
