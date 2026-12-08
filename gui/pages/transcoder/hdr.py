"""gui/pages/transcoder/hdr.py - HDR to SDR

HDR video from phones (iPhone, Pixel, Galaxy), cameras, games and streaming
looks grey and washed out in most editors, browsers, chat apps and on
ordinary screens.  This converts it to normal (SDR, BT.709) video that looks
right everywhere:

* detects HDR10, HDR10+, HLG and Dolby Vision, and the brightness the video
  was mastered for;
* GPU tone mapping (libplacebo: BT.2390 with scene-by-scene brightness, the
  only way to get Dolby Vision profile 5 colours right) or CPU (zscale);
* removes the HDR descriptions from the result so TVs and players don't treat
  it as HDR;
* a last touch to the look (brightness of the mid-tones, colour), seen live
  in the before/after preview;
* before/after preview, sound and subtitles kept.
"""

from __future__ import annotations

from functools import partial

from PySide6.QtCore import Property, Signal, Slot

from core import capabilities, hdr, tasks, ui
from core import ffmpeg as ff
from core.i18n import Labels, t, t_or
from core.ops.hdr_args import subtitle_args
from core.ops.shared import RenderJob
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.compare import Compare
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import BooleanVar, IntVar, StringVar

ASSUME = Labels(
    "hdr.assume",
    {
        "": "From the file",
        "pq": "Treat as HDR10 / PQ (tags were lost)",
        "hlg": "Treat as HLG (tags were lost)",
    },
)

#: how hdr.CURVES is shown (in the current language)
CURVE_LABELS = Labels("hdr.curves", {k: v.label for k, v in hdr.CURVES.items()})


def _inspect(path: str) -> tuple[ff.MediaInfo | None, hdr.HdrInfo]:
    """Worker: what kind of HDR (if any) *path* holds."""
    info = ff.try_probe(path)
    found = hdr.inspect(info, path) if info is not None and info.has_video else hdr.HdrInfo()
    return info, found


class HdrToSdrPage(Page):
    TOOL = ToolId.HDR_TO_SDR

    shownChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._info: ff.MediaInfo | None = None
        self._inspecting: str | None = None  # the file being read in the background
        self._hdr = hdr.HdrInfo()
        self._job: str | None = None
        self._kind_text = t("hdr.choose_an_hdr_video_from_a_phone")
        self._kind_tone = ""
        self._gpu_note = ""
        self.src_row = FileBox(on_change=self._source_changed)
        self.compare = Compare()
        known = capabilities.peek("vulkan")  # None: still being checked (never block the window)
        self.gpu_ok = bool(known)
        self.engine_var = StringVar("gpu" if self.gpu_ok else "cpu")
        if known is None:
            self._gpu_note = t("hdr.checking_the_graphics_driver")
            capabilities.on_ready("vulkan", self._gpu_known)
        elif not known:
            self._gpu_note = t("hdr.no_vulkan")
        self.curve_var = StringVar(CURVE_LABELS["bt2390"])
        self.adaptive_var = BooleanVar(True)
        self.assume_var = StringVar(ASSUME[""])
        self.bright_var = IntVar(0)
        self.colour_var = IntVar(100)
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9", "prores"))
        self.out_row = SaveBox(
            suggest=lambda: self.suggest_output(self.src_row.path, "sdr", ".mp4")
        )
        for var in (
            self.engine_var,
            self.curve_var,
            self.adaptive_var,
            self.assume_var,
            self.bright_var,
            self.colour_var,
        ):
            var.trace_add("write", lambda *_: self._changed())
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_curves(self) -> list[str]:
        return list(CURVE_LABELS.values())

    def _g_assume(self) -> list[str]:
        return list(ASSUME.values())

    def _g_kind(self) -> str:
        return self._kind_text

    def _g_tone(self) -> str:
        return self._kind_tone

    def _g_gpu_ok(self) -> bool:
        return self.gpu_ok

    def _g_gpu_note(self) -> str:
        return self._gpu_note

    curveChoices = Property("QVariantList", _g_curves, constant=True)  # type: ignore[assignment]
    assumeChoices = Property("QVariantList", _g_assume, constant=True)  # type: ignore[assignment]
    kindText = Property(str, _g_kind, notify=shownChanged)  # type: ignore[assignment]
    kindTone = Property(str, _g_tone, notify=shownChanged)  # type: ignore[assignment]
    gpuOk = Property(bool, _g_gpu_ok, notify=shownChanged)  # type: ignore[assignment]
    gpuNote = Property(str, _g_gpu_note, notify=shownChanged)  # type: ignore[assignment]

    @Slot()
    def reset_look(self) -> None:
        self.bright_var.set(0)
        self.colour_var.set(100)

    def _gpu_known(self, ok: bool) -> None:
        self.gpu_ok = bool(ok)
        self._gpu_note = "" if ok else t("hdr.no_vulkan")
        self.shownChanged.emit()
        if ok:
            self.engine_var.set("gpu")  # the default whenever the GPU works
        self._changed()

    def _say(self, text: str, tone: str = "") -> None:
        self._kind_text, self._kind_tone = text, tone
        self.shownChanged.emit()

    # ── State ─────────────────────────────────────────────────────────
    def load_file(self, path: str) -> bool:
        self.src_row.set(path)
        self._source_changed(path)
        return True

    def _curve(self) -> str:
        return CURVE_LABELS.code_of(self.curve_var.get(), "bt2390")

    def _assume(self) -> str:
        return ASSUME.code_of(self.assume_var.get(), "")

    def _gpu(self) -> bool:
        return self.gpu_ok and self.engine_var.get() == "gpu"

    def chain(self, out_fmt: str = "yuv420p") -> str:
        return hdr.sdr_chain(
            gpu=self._gpu(),
            curve=self._curve(),
            out_fmt=out_fmt,
            adaptive=bool(self.adaptive_var.get()),
            assume=self._assume(),
            brightness=self.bright_var.get() / 100,
            saturation=self.colour_var.get() / 100,
        )

    def _source_changed(self, path: str) -> None:
        if path == self._inspecting:
            return
        self._info, self._hdr, self._inspecting = None, hdr.HdrInfo(), path  # nothing stale
        self._say(t("hdr.reading_the_file"))
        tasks.submit(
            partial(_inspect, path),
            on_done=lambda res: self._inspected(path, *res),
            name="HdrInspect",
        )

    def _inspected(self, path: str, info: ff.MediaInfo | None, found: hdr.HdrInfo) -> None:
        if path != self.src_row.path:  # another file was chosen meanwhile
            return
        self._info, self._hdr, self._inspecting = info, found, None
        if self._info is None or not self._info.has_video:
            self._say(t("hdr.can_t_read_this_file_as_video"), "bad")
        elif self._hdr.is_hdr:
            note = ""
            if self._hdr.needs_gpu:
                note = (
                    "  -  Dolby Vision without an HDR10 layer: use GPU mode, the CPU gets its colours wrong."
                    if self.gpu_ok
                    else "  -  Dolby Vision without an HDR10 layer: colours will be off "
                    "without a Vulkan graphics driver."
                )
            self._say(f"{self._hdr.label()}{note}", "warn" if note else "ok")
        else:
            self._say(t("hdr.this_video_isn_t_tagged_as_hdr_2"))
        self.compare.load(path)
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "sdr", ".mp4"))
        self._changed()

    def _changed(self) -> None:
        if self._job is not None:
            ui.after_cancel(self._job)
        self._job = self.after(250, self._refresh)

    def _refresh(self) -> None:
        self._job = None
        if self._hdr.is_hdr or self._assume():
            self.compare.set_filter(self.chain())
        else:
            self.compare.set_filter("")

    # ── Render ────────────────────────────────────────────────────────
    def _render(self) -> None:
        src = self.src_row.path
        if self._inspecting:
            dialogs.showinfo(t("hdr.hdr_to_sdr"), t("hdr.still_reading_the_file_try_again_in"))
            return
        info = common.check_source(self, src)
        if info is None:
            return
        if not (self._hdr.is_hdr or self._assume()):
            dialogs.showwarning(t("hdr.not_hdr"), t("hdr.this_video_isn_t_tagged_as_hdr"))
            return
        if (
            self._hdr.needs_gpu
            and not self._gpu()
            and not dialogs.askyesno(
                t("hdr.dolby_vision"), t("hdr.this_dolby_vision_video_has_no_hdr10")
            )
        ):
            return
        out = common.output_for(self, self.out_row, src, "sdr")
        if not out:
            return
        venc = self.encoder.video_encode(common.container_of(out))
        ten = venc.pix_fmt.endswith(("10le", "p010le", "p010")) if venc.pix_fmt else False
        chain = self.chain("yuv420p10le" if ten else "yuv420p")
        self.log_line(
            t(
                "hdr.value_sdr_value2_curves",
                value=self._hdr.label() if self._hdr.is_hdr else "Assumed HDR",
                value2="GPU" if self._gpu() else "CPU",
                curves=CURVE_LABELS[self._curve()],
            )
        )
        common.render(
            self,
            RenderJob(
                src=src,
                info=info,
                out=out,
                chain=chain,
                name=t_or("hdr.hdr_to_sdr", "HDR to SDR"),
                extra_args=subtitle_args(info, common.container_of(out)),
                pre_input=ff.VULKAN_DEVICE if self._gpu() else (),
            ),
            encoder=venc,
        )
