"""Custom tabs: previews - a frame with a slider, the file playing, the source
beside the result, the sound's waveform, or the file's facts.  Each shows the
tab's main file, or the result once the actions have made one."""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk
from typing import ClassVar

from core import ffmpeg as ff
from core import tasks
from core.custom_tabs import Preview
from core.i18n import t
from core.scaling import px
from tabs.base_tab import CLR, MONO_FONT, UI_FONT
from tabs.custom.blocks.base import LABEL, BlockView, Field
from tabs.widgets import FramePreview

_SHOWS = (
    (Preview.FRAME.value, "custom.preview.frame"),
    (Preview.PLAYER.value, "custom.preview.player"),
    (Preview.COMPARE.value, "custom.preview.compare"),
    (Preview.WAVEFORM.value, "custom.preview.waveform"),
    (Preview.INFO.value, "custom.preview.info"),
)
_OF = (
    ("auto", "custom.preview.of_auto"),
    ("source", "custom.preview.of_source"),
    ("result", "custom.preview.of_result"),
)
W, H = 480, 270


class PreviewView(BlockView):
    TITLE: ClassVar[str] = "custom.block.preview"
    FIELDS: ClassVar[tuple[Field, ...]] = (
        LABEL,
        Field("show", "custom.field.show", "choice", Preview.FRAME.value, _SHOWS),
        Field("of", "custom.field.of", "choice", "auto", _OF),
    )

    def build(self, box: tk.LabelFrame) -> None:
        self.show = Preview(str(self.option("show")) or Preview.FRAME.value)
        self.views: list[FramePreview] = []
        self.pos = tk.DoubleVar(value=0.0)
        self.duration = 0.0
        if self.show in (Preview.FRAME, Preview.PLAYER, Preview.COMPARE):
            self._build_frames(box)
        elif self.show is Preview.WAVEFORM:
            self.wave = tk.Canvas(
                box, width=px(W * 2), height=px(90), bg="#000000", highlightthickness=0
            )
            self.wave.pack(fill="x")
        else:
            self.facts = tk.Label(
                box,
                text=t("custom.preview.nothing"),
                font=(MONO_FONT, 9),
                justify="left",
                anchor="w",
            )
            self.facts.pack(fill="x")
        self.ctx.on_source(lambda path: self._shown(path, result=False))
        self.ctx.on_result(lambda path: self._shown(path, result=True))

    def _build_frames(self, box: tk.LabelFrame) -> None:
        row = tk.Frame(box)
        row.pack(anchor="w")
        count = 2 if self.show is Preview.COMPARE else 1
        for i in range(count):
            col = tk.Frame(row)
            col.pack(side="left", padx=px(0, 8))
            if count == 2:
                text = t("preview.before") if i == 0 else t("preview.after")
                tk.Label(col, text=text, fg=CLR["fgdim"], font=(UI_FONT, 9, "bold")).pack(
                    anchor="w"
                )
            view = FramePreview(
                col, W if count == 1 else W * 3 // 4, H if count == 1 else H * 3 // 4
            )
            view.pack()
            self.views.append(view)
        bar = tk.Frame(box)
        bar.pack(fill="x", pady=px(4, 0))
        if self.show is not Preview.FRAME:
            self.play_btn = tk.Button(
                bar, text=t("preview.play_live"), relief="flat", command=self._play
            )
            self.play_btn.pack(side="left")
        self.scale = ttk.Scale(
            bar, from_=0, to=1, variable=self.pos, length=px(W), command=lambda _v: self._moved()
        )
        self.scale.pack(side="left", fill="x", expand=True, padx=px(8))

    def _wanted(self, result: bool) -> bool:
        of = str(self.option("of") or "auto")
        if self.show is Preview.COMPARE:
            return True
        return of == "auto" or (of == "result") == result

    def _shown(self, path: str, *, result: bool) -> None:
        if not path or not os.path.isfile(path) or not self._wanted(result):
            return
        if self.show is Preview.COMPARE:
            view = self.views[1 if result else 0]
            if not result:  # a new file: the old result no longer belongs to it
                self.views[1].clear()
            self._load(view, path, result=result)
        elif self.views:
            self._load(self.views[0], path, result=result)
        elif self.show is Preview.WAVEFORM:
            self._waveform(path)
        else:
            self._facts(path)

    def _load(self, view: FramePreview, path: str, *, result: bool) -> None:
        info = ff.try_probe(path)
        length = info.duration if info else 0.0
        if not result:
            self.duration = length
            self.scale.configure(to=max(length, 0.01))
            if float(self.pos.get()) <= 0 < length:  # the very start is often black
                self.pos.set(round(length * 0.25, 2))
            self.ctx.moment = float(self.pos.get())
        view.load(path, length, self._at(view, result=result))

    def _at(self, view: FramePreview, *, result: bool) -> float:
        """Where *view* shows the slider's moment (a tried piece starts later in the file)."""
        at = float(self.pos.get())
        return max(0.0, at - self.ctx.result_from) if result else at

    def _moved(self) -> None:
        self.ctx.moment = float(self.pos.get())
        for i, view in enumerate(self.views):
            if view.path:
                result = view.path == self.ctx.result and (
                    self.show is not Preview.COMPARE or i == 1
                )
                view.show(self._at(view, result=result))

    def _play(self) -> None:
        playing = any(v.playing for v in self.views)
        for view in self.views:
            if playing:
                view.stop()
            elif view.path:
                view.play()
        self.play_btn.config(text=t("preview.play_live") if playing else t("preview.stop_live"))

    def _waveform(self, path: str) -> None:
        from core.timeline_media import peaks

        def draw(levels: list[float]) -> None:
            c = self.wave
            if not c.winfo_exists():
                return
            c.delete("all")
            w, h = max(c.winfo_width(), px(200)), px(90)
            if not levels:
                c.create_text(w // 2, h // 2, text=t("custom.preview.no_sound"), fill="#888888")
                return
            step = max(1, len(levels) // w)
            for x in range(min(w, len(levels) // step)):
                level = max(levels[x * step : (x + 1) * step])
                c.create_line(
                    x, h / 2 - level * h / 2, x, h / 2 + level * h / 2, fill=CLR["accent"]
                )

        tasks.submit(lambda: peaks(path, timeout=120), on_done=draw, name="CustomWave")

    def _facts(self, path: str) -> None:
        def show(info: ff.MediaInfo | None) -> None:
            if not self.facts.winfo_exists():
                return
            if info is None:
                self.facts.config(text=t("custom.preview.unreadable"))
                return
            lines = [
                os.path.basename(path),
                f"{ff.format_time(info.duration)}  ·  {info.size / 1e6:.1f} MB  ·  {info.format_name}",
            ]
            for s in info.streams:
                bits = [s.type or "?", s.codec or "?"]
                if s.type == "video":
                    bits.append(f"{s.width}x{s.height}")
                lines.append("  " + "  ".join(str(b) for b in bits))
            self.facts.config(text="\n".join(lines))

        tasks.submit(lambda: ff.try_probe(path, use_cache=False), on_done=show, name="CustomFacts")

    def close(self) -> None:
        for view in self.views:
            view.stop()
