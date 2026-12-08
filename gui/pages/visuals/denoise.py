"""gui/pages/visuals/denoise.py - Video Denoiser

Remove sensor noise, grain and compression mush with a before/after view:

* Fast (hqdn3d) - quick spatial + temporal smoothing, fine for most clips.
* Best quality (non-local means) - keeps detail; on the GPU (Vulkan) when
  available, which is many times faster than the CPU version.
* Temporal (atadenoise) - averages over time; ideal for locked-off shots.
* Grain (fftdnoiz) - frequency-domain cleaning for film grain.
"""

from __future__ import annotations

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core import filters as fl
from core import ui
from core.i18n import Choices, Labels, t
from core.ops.denoise import denoise_chain, with_cleanup
from core.ops.shared import RenderJob
from core.tools import ToolId
from gui.kit import common
from gui.kit.compare import Compare
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import BooleanVar, DoubleVar, StringVar

METHODS = Labels(
    "denoise.methods",
    {
        "fast": "Fast - spatial + temporal (hqdn3d)",
        "nlm": "Best quality - non-local means",
        "temporal": "Temporal - static / tripod shots (atadenoise)",
        "grain": "Film grain - frequency domain",
        "flicker": "Flicker - time-lapses, flickering lights (deflicker)",
    },
)
PRESETS = Choices(
    "denoise.presets", {"Light": 2.5, "Medium": 5.0, "Strong": 7.5, "Very strong": 10.0}
)


class DenoisePage(Page):
    TOOL = ToolId.DENOISE

    noteChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self._info: ff.MediaInfo | None = None
        self._job: str | None = None
        self._gpu_note = ""
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self.compare = Compare()
        self.method_var = StringVar(METHODS["fast"])
        self.strength_var = DoubleVar(PRESETS["Medium"])
        self.deblock_var = BooleanVar(False)
        self.deband_var = BooleanVar(False)
        for var in (self.method_var, self.strength_var, self.deblock_var, self.deband_var):
            var.trace_add("write", lambda *_: self._changed())
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9", "prores"))
        self.out_row = SaveBox(suggest=lambda: self.suggest_output(self.src_row.path, "denoised"))
        self.main_action = self._render
        self._changed()

    # what the QML shows ────────────────────────────────────────────────────
    def _g_methods(self) -> list[str]:
        return list(METHODS.values())

    def _g_presets(self) -> list[dict[str, object]]:
        return [{"text": name, "value": value} for name, value in PRESETS.items()]

    def _g_note(self) -> str:
        return self._gpu_note

    methodChoices = Property("QVariantList", _g_methods, constant=True)  # type: ignore[assignment]
    presets = Property("QVariantList", _g_presets, constant=True)  # type: ignore[assignment]
    gpuNote = Property(str, _g_note, notify=noteChanged)  # type: ignore[assignment]

    @Slot(float)
    def preset(self, value: float) -> None:
        self._preset(value)

    # ────────────────────────────────────────────────────────────────────────
    def _preset(self, value: float) -> None:
        self.strength_var.set(value)
        self._changed()

    def _method(self) -> str:
        return next((k for k, v in METHODS.items() if v == self.method_var.get()), "fast")

    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        self.compare.load(path)
        self._changed()
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "denoised"))

    def _changed(self) -> None:
        nlm = self._method() == "nlm"
        note = t("denoise.gpu_used" if fl.vulkan_ok() else "denoise.cpu_slow") if nlm else ""
        if note != self._gpu_note:
            self._gpu_note = note
            self.noteChanged.emit()
        if self._job is not None:
            ui.after_cancel(self._job)
        self._job = self.after(300, self._refresh)

    def _refresh(self) -> None:
        self._job = None
        self.compare.set_filter(self._chain(denoise_chain(self._method(), self._strength())))

    def _strength(self) -> float:
        return float(self.strength_var.get())

    def _chain(self, denoise: str) -> str:
        """*denoise* with the compression clean-ups ticked."""
        return with_cleanup(denoise, deblock=self.deblock_var.get(), deband=self.deband_var.get())

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        out = common.output_for(self, self.out_row, src, "denoised")
        if not out:
            return
        gpu = self._method() == "nlm" and fl.vulkan_ok()
        chain = self._chain(
            denoise_chain(self._method(), self._strength(), gpu=gpu, ten_bit=self.encoder.ten_bit)
        )
        common.render(
            self,
            RenderJob(
                src=src,
                info=info,
                out=out,
                chain=chain,
                name="Denoise",
                pre_input=ff.VULKAN_DEVICE if gpu else (),
            ),
            encoder=self.encoder,
        )
