"""gui/pages/audio/replacer.py - Audio Replacer

Swap or mix a video's soundtrack with another audio file (music, a voice-over, a
cleaned recording).  The video always keeps its full length: the new audio is
offset (positive or negative), optionally looped and faded, and padded or
trimmed to the picture.  Mixing keeps both at the levels chosen (no automatic
halving) with a limiter against clipping.  The new audio can also be added as an
extra track (a commentary, another language), the original kept as the first.
"""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Slot

from core import ffmpeg as ff
from core.i18n import Labels, t
from core.ops import audio_replace as ar
from core.ops.shared import strip_audio_cmd
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import BooleanVar, DoubleVar, StringVar

MODES = Labels(
    "replacer.modes",
    {
        "replace": "Replace the soundtrack",
        "mix": "Mix with the original sound",
        "strip": "Remove all sound",
    },
)


def modes() -> dict[str, str]:
    """Every mode by its code, as shown (in the current language)."""
    shown = dict(MODES.items())
    return {
        "replace": shown["replace"],
        "mix": shown["mix"],
        "add": t("replacer.modes.add"),
        "strip": shown["strip"],
    }


class AudioReplacerPage(Page):
    TOOL = ToolId.AUDIO_REPLACER

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self.src_row = FileBox(self.src_var, on_change=self._source_chosen)
        self.audio_row = FileBox(kind="media", drops="audio")
        self.out_row = SaveBox(suggest=lambda: self.suggest_output(self.src_row.path, "new_audio"))
        self.mode_var = StringVar(MODES["replace"])
        self.new_vol = DoubleVar(1.0)
        self.orig_vol = DoubleVar(0.35)
        self.offset_var = StringVar("0")
        self.loop_var = BooleanVar(False)
        self.fade_var = BooleanVar(True)
        self.main_action = self._render

    def _source_chosen(self, path: str) -> None:
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "new_audio"))

    # what the QML shows ────────────────────────────────────────────────────
    def _modes(self) -> list[str]:
        return list(modes().values())

    modeChoices = Property("QVariantList", _modes, constant=True)  # type: ignore[assignment]

    def _mode(self) -> str:
        return next((k for k, v in modes().items() if v == self.mode_var.get()), "replace")

    @Slot(result=str)
    def mode(self) -> str:
        return self._mode()

    # the render ────────────────────────────────────────────────────────────
    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        mode = self._mode()
        out = common.output_for(self, self.out_row, src, "new_audio", inputs=[self.audio_row.path])
        if not out:
            return
        if mode == "strip":
            cmd = strip_audio_cmd(src, out)
        else:
            ainfo = common.check_source(
                self, self.audio_row.path, need_video=False, what="New audio"
            )
            if ainfo is None:
                return
            try:
                offset = ff.parse_time(self.offset_var.get().lstrip("-") or "0") * (
                    -1 if self.offset_var.get().strip().startswith("-") else 1
                )
            except ValueError as exc:
                dialogs.showwarning(t("common.warning"), str(exc))
                return
            r = ar.Replacement(
                mix=mode == "mix",
                offset=offset,
                new_volume=float(self.new_vol.get()),
                original_volume=float(self.orig_vol.get()),
                loop=self.loop_var.get(),
                fade=1.0 if self.fade_var.get() else 0.0,
            )
            cmd = ar.replace_cmd(src, self.audio_row.path, out, info, r, add=mode == "add")
        self.run_ffmpeg(
            cmd,
            on_done=lambda rc: self.show_result(rc, out),
            duration=info.duration or None,
            output=out,
            inputs=[src, self.audio_row.path],
            name="Audio Replacer",
        )


__all__ = ["AudioReplacerPage", "QObject"]
