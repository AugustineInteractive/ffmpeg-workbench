"""gui/pages/audio/voice_isolation.py - Voice Isolation

Remove background noise from speech.

* Neural (RNNoise / arnndn): five bundled models for different kinds of signal
  and noise, or your own .rnnn file.  Blend keeps some of the original.
* Spectral (afftdn): classic FFT noise reduction with a noise floor.
* Non-local means (anlmdn): only offered when it passes a self-test - the
  filter crashes in some FFmpeg builds.

Optional rumble filter, preview - of the result, or of just what is taken away,
to check no voice goes with the noise - audio-only or video output.
"""

from __future__ import annotations

import os

from PySide6.QtCore import Property, Signal, Slot

from core import capabilities
from core.i18n import Labels, t, t_or
from core.ops.shared import audio_filter_cmd
from core.ops.voice_isolation import denoise_filter, models_dir
from core.tools import ToolId
from gui.kit import common, dialogs, listen
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import BooleanVar, DoubleVar, StringVar

MODELS = Labels(
    "voice_isolation.models",
    {  # file: label (signal / noise the model was trained for)
        "sh.rnnn": "Speech, recorded in a room - best for talking",
        "bd.rnnn": "Voice incl. laughter, recording noise",
        "lq.rnnn": "Voice, general background noise",
        "cb.rnnn": "Any sound, recording noise",
        "mp.rnnn": "Any sound, general background noise",
    },
)


def _custom() -> str:
    """The choice that means "a model file of your own"."""
    return t_or("voice_isolation.custom_model", "Custom model (.rnnn file)…")


def anlmdn_works() -> bool:
    """anlmdn crashes in some FFmpeg builds: it is tested once (core.capabilities)."""
    return bool(capabilities.get("anlmdn"))


class VoiceIsolationPage(Page):
    TOOL = ToolId.VOICE_ISOLATION
    methodsChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self.src_row = FileBox(self.src_var, kind="media", on_change=self._source_chosen)
        self.method_var = StringVar("neural")
        self._nlm = bool(capabilities.peek("anlmdn", False))
        if capabilities.peek("anlmdn") is None:  # not known yet: offered once the self-test passes
            capabilities.on_ready("anlmdn", self._nlm_known)
        self.model_var = StringVar(MODELS["sh.rnnn"])
        self.custom_row = FileBox(kind="any", describe=False)
        self.blend_var = DoubleVar(0.0)
        self.floor_var = StringVar("-30")
        self.red_var = StringVar("12")
        self.rumble_var = BooleanVar(True)
        self.out_row = SaveBox(
            kind="media", suggest=lambda: self.suggest_output(self.src_row.path, "clean")
        )
        self.main_action = self._render

    def _source_chosen(self, path: str) -> None:
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "clean"))

    def _nlm_known(self, ok: object) -> None:
        self._nlm = bool(ok)
        self.methodsChanged.emit()

    # what the QML shows ────────────────────────────────────────────────────
    def _g_methods(self) -> list[dict[str, str]]:
        methods = [
            {
                "value": "neural",
                "text": t_or(
                    "voice_isolation.neural_network_rnnoise_recommended",
                    "Neural network (RNNoise) - recommended",
                ),
            },
            {
                "value": "fft",
                "text": t_or(
                    "voice_isolation.spectral_noise_reduction_fft", "Spectral noise reduction (FFT)"
                ),
            },
        ]
        if self._nlm:
            methods.append(
                {"value": "nlm", "text": t_or("voice_isolation.non_local_means", "Non-local means")}
            )
        return methods

    def _g_models(self) -> list[str]:
        return [*MODELS.values(), _custom()]

    def _g_custom(self) -> str:
        return _custom()

    methodChoices = Property("QVariantList", _g_methods, notify=methodsChanged)  # type: ignore[assignment]
    modelChoices = Property("QVariantList", _g_models, constant=True)  # type: ignore[assignment]
    customChoice = Property(str, _g_custom, constant=True)  # type: ignore[assignment]

    # ── the filter ──────────────────────────────────────────────────────────
    def _filter(self, removed: bool = False) -> str:
        """The clean-up filter (*removed*: what it takes away, alone)."""
        method = self.method_var.get()
        model = ""
        if method == "neural":
            if self.model_var.get() == _custom():
                model = self.custom_row.path
                if not model or not os.path.isfile(model):
                    raise ValueError("Choose a custom .rnnn model file.")
            else:
                name = MODELS.code_of(self.model_var.get(), "sh.rnnn")
                model = os.path.join(models_dir(), name)
                if not os.path.isfile(model):
                    raise ValueError(f"The bundled model is missing: {model}")
        return denoise_filter(
            method,
            model=model,
            blend=float(self.blend_var.get()),
            floor_db=common.number(
                self.floor_var.get(), t("voice_isolation.noise_floor"), -80, -20
            ),
            reduction_db=common.number(
                self.red_var.get(), t("voice_isolation.reduction"), 0.01, 97
            ),
            rumble=self.rumble_var.get(),
            removed=removed,
        )

    @Slot()
    def preview(self) -> None:
        self._preview(removed=False)

    def _preview(self, removed: bool = False) -> None:
        try:
            af = self._filter(removed)
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        listen.preview_audio(self.src_row.path, af)

    @Slot()
    def previewRemoved(self) -> None:
        """Listen to just what the clean-up takes away: noise, never words."""
        self._preview(removed=True)

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src, need_video=False)
        if info is None:
            return
        if not info.has_audio:
            dialogs.showwarning(t("common.warning"), t("voice_changer.this_file_has_no_audio"))
            return
        try:
            af = self._filter()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        out = common.output_for(self, self.out_row, src, "clean")
        if not out:
            return
        cmd = audio_filter_cmd(src, af, out, info)
        self.run_ffmpeg(
            cmd,
            on_done=lambda rc: self.show_result(rc, out),
            duration=info.duration or None,
            output=out,
            inputs=[src],
            name="Voice Isolation",
        )
