"""gui/pages/transcoder/scaler.py - Resolution Scaler

Any size (presets turn with portrait videos, custom sizes and x2/x3/x4/half),
keep the shape / add bars / crop / stretch, with the right scaler for the
direction - GPU upscaling through libplacebo (Vulkan) when available, Lanczos +
gentle sharpening on the CPU otherwise, area averaging for big reductions.
"""

from __future__ import annotations

from PySide6.QtCore import Property, Signal

from core import ffmpeg as ff
from core import filters as fl
from core import upscale
from core.i18n import Choices, Labels, t, t_or
from core.ops.scaler import GPU_METHODS, geometry, scale_chain
from core.ops.shared import RenderJob
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import DoubleVar, StringVar

SIZES = Choices(
    "scaler.sizes",
    {
        "8K (7680×4320)": (7680, 4320),
        "4K UHD (3840×2160)": (3840, 2160),
        "1440p (2560×1440)": (2560, 1440),
        "1080p (1920×1080)": (1920, 1080),
        "720p (1280×720)": (1280, 720),
        "480p (854×480)": (854, 480),
        "360p (640×360)": (640, 360),
        "Twice the size (×2)": (2, 0),
        "Three times (×3)": (3, 0),
        "Four times (×4)": (4, 0),
        "Half the size (½)": (-2, 0),
        "Custom size": (0, 0),
    },
)
SHAPES = Labels(
    "scaler.shapes",
    {
        "fit": "Keep the shape (fit inside the size)",
        "pad": "Keep the shape, add bars to fill the size",
        "blur": "Keep the shape, fill the sides with a blurred copy",
        "crop": "Fill the size, crop the edges",
        "stretch": "Stretch to the size exactly",
    },
)
METHODS = Labels(
    "scaler.methods",
    {
        "auto": "Automatic (best for the direction)",
        "gpu": "GPU - libplacebo EWA Lanczos sharp",
        "lanczos": "Lanczos (sharp)",
        "bicubic": "Bicubic (soft)",
        "area": "Area (smooth downscale)",
        "neighbor": "Nearest (pixel art)",
    },
)
# the upscaling shaders, named by what they are (their names stay as they are)
METHODS.english.update(
    {
        key: t_or("scaler.upscale_with", "Upscale") + ": " + spec[0]
        for key, spec in upscale.SHADERS.items()
    }
)


class ResolutionScalerPage(Page):
    TOOL = ToolId.RESOLUTION_SCALER

    shownChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._info: ff.MediaInfo | None = None
        self._about = ""
        self._result = ""
        self.src_row = FileBox(on_change=self._source_changed, describe=False)
        self.src_var = self.src_row.var
        self.size_var = StringVar(list(SIZES)[3])
        self.w_var, self.h_var = StringVar("1920"), StringVar("1080")
        self.shape_var = StringVar(SHAPES["fit"])
        self.method_var = StringVar(METHODS["auto"])
        self.sharpen_var = DoubleVar(0.3)
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9", "prores", "ffv1"))
        self.out_row = SaveBox(
            suggest=lambda: self.suggest_output(self.src_row.path, self._suffix())
        )
        self.out_var = self.out_row.var
        for v in (self.size_var, self.shape_var, self.w_var, self.h_var):
            v.trace_add("write", lambda *_: self._update())
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_sizes(self) -> list[str]:
        return list(SIZES)

    def _g_shapes(self) -> list[str]:
        return list(SHAPES.values())

    def _g_methods(self) -> list[str]:
        have: set[str] = set(upscale.available()) if fl.vulkan_ok() else set()
        return [
            v
            for k, v in METHODS.items()
            if k not in GPU_METHODS or (k == "gpu" and fl.vulkan_ok()) or k in have
        ]

    def _g_about(self) -> str:
        return self._about

    def _g_result(self) -> str:
        return self._result

    def _g_custom(self) -> bool:
        return (SIZES.get(self.size_var.get()) or (1, 1)) == (0, 0)

    sizeChoices = Property("QVariantList", _g_sizes, constant=True)  # type: ignore[assignment]
    shapeChoices = Property("QVariantList", _g_shapes, constant=True)  # type: ignore[assignment]
    methodChoices = Property("QVariantList", _g_methods, constant=True)  # type: ignore[assignment]
    about = Property(str, _g_about, notify=shownChanged)  # type: ignore[assignment]
    result = Property(str, _g_result, notify=shownChanged)  # type: ignore[assignment]
    custom = Property(bool, _g_custom, notify=shownChanged)  # type: ignore[assignment]

    # ────────────────────────────────────────────────────────────────────────
    def _box(self, info: ff.MediaInfo) -> tuple[float, float]:
        label = self.size_var.get()
        a, b = SIZES.get(label) or SIZES[list(SIZES)[3]]
        sw, sh = common.even_size(info)
        if a == 0:
            return (
                int(common.number(self.w_var.get(), t("region_blur.width_col"), 16, 16384)),
                int(common.number(self.h_var.get(), t("region_blur.height_col"), 16, 16384)),
            )
        if b == 0:
            f = 0.5 if a < 0 else a
            return sw * f, sh * f
        return (b, a) if sh > sw else (a, b)  # portrait videos turn the preset round

    def _shape(self) -> str:
        return next((k for k, v in SHAPES.items() if v == self.shape_var.get()), "fit")

    def _method(self) -> str:
        return next((k for k, v in METHODS.items() if v == self.method_var.get()), "auto")

    def _suffix(self) -> str:
        info = self._info
        if info is None or not info.has_video:
            return "scaled"
        try:
            _s, (ow, oh) = geometry(common.even_size(info), self._box(info), self._shape())
            return f"{ow}x{oh}"
        except ValueError:
            return "scaled"

    def _source_changed(self, path: str) -> None:
        self._info = info = ff.try_probe(path)
        if info is not None and info.has_video:
            w, h = common.even_size(info)
            self._about = t(
                "scaler.now_w_h_fps_3g_fps_duration",
                w=w,
                h=h,
                fps=info.require_video().fps,
                duration=ff.format_time(info.duration),
            )
        self.out_row.set(self.suggest_output(path, self._suffix()))
        self._update()

    def _update(self) -> None:
        info = self._info
        self._result = ""
        if info is not None and info.has_video:
            try:
                (w, h), (ow, oh) = geometry(common.even_size(info), self._box(info), self._shape())
                sw, sh = common.even_size(info)
                verb = (
                    "Upscale"
                    if w * h > sw * sh
                    else "Downscale"
                    if w * h < sw * sh
                    else "Same size"
                )
                self._result = f"{verb}: {sw}×{sh} → {ow}×{oh}"
            except ValueError:
                pass
        self.shownChanged.emit()

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        self._info = info
        try:
            box = self._box(info)
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        gpu = fl.vulkan_ok()
        try:
            chain = scale_chain(
                common.even_size(info),
                box,
                self._shape(),
                self._method(),
                sharpen=float(self.sharpen_var.get()),
                gpu=gpu,
                pix_fmt="yuv420p10le" if self.encoder.ten_bit else "yuv420p",
                tags=upscale.tags_of(info.require_video()),
            )
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        if "libplacebo" in chain and not gpu:
            dialogs.showwarning(
                t("common.warning"), t("scaler.gpu_scaling_isn_t_available_on_this")
            )
            return
        out = common.output_for(self, self.out_row, src, self._suffix())
        if not out:
            return
        self.log_line(chain)
        common.render(
            self,
            RenderJob(
                src=src,
                info=info,
                out=out,
                chain=chain,
                name="Resolution Scaler",
                pre_input=list(ff.VULKAN_DEVICE) if "libplacebo" in chain else [],
            ),
            encoder=self.encoder,
        )
