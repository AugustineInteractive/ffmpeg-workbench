"""
core/hdr.py  -  What kind of HDR a video is, and turning it into SDR

``inspect(info, path)`` tells HDR10, HDR10+, HLG and Dolby Vision apart and
reads the brightness the video was mastered for (mastering display peak,
MaxCLL/MaxFALL) from the stream and its first frame.

``sdr_chain(...)`` is the filter chain that converts it to normal (SDR,
BT.709) video:

* GPU (libplacebo on Vulkan) - the best result: BT.2390 tone mapping with
  scene-by-scene brightness detection, perceptual gamut mapping, and the
  only path that understands Dolby Vision profile 5 (whose colours are
  otherwise wrong - purple and green);
* CPU (zscale + tonemap) - works everywhere.

Both remove the HDR descriptions from the frames (filters.STRIP_HDR) so the
SDR file isn't mistaken for HDR by TVs and players.  ``look_filter(...)`` is a
last touch to the converted picture: brighter or darker mid-tones and more or
less colour, for the scenes a tone curve leaves dim or flat.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, NamedTuple

from core import ffmpeg as ff
from core import filters as fl


class Curve(NamedTuple):
    """One row of CURVES: how it's named, libplacebo's tone-mapping curve, zscale/tonemap's (CPU) curve."""

    label: str
    placebo: str
    cpu: str


#: id: (label, libplacebo curve, CPU tonemap curve)
CURVES = {
    "bt2390": Curve("Standard (BT.2390) - recommended", "bt.2390", "hable"),
    "spline": Curve("Softer highlights (spline)", "spline", "mobius"),
    "bt2446a": Curve("Broadcast (BT.2446a)", "bt.2446a", "hable"),
    "hable": Curve("Filmic, more contrast (Hable)", "hable", "hable"),
    "mobius": Curve("Vivid colours (Mobius)", "mobius", "mobius"),
    "reinhard": Curve("Simple (Reinhard)", "reinhard", "reinhard"),
    "clip": Curve("No compression - clip the highlights", "clip", "clip"),
}


@dataclass
class HdrInfo:
    kind: str = ""  # "", "HDR10", "HDR10+", "HLG", "Dolby Vision"
    transfer: str = ""
    dv_profile: int = 0
    dv_compat: int = -1  # base layer: 0 none (profile 5), 1 HDR10, 2 SDR, 4 HLG
    mastering_nits: float = 0.0  # peak of the mastering display
    max_cll: int = 0  # brightest pixel (nits)
    max_fall: int = 0  # brightest frame average (nits)

    @property
    def is_hdr(self) -> bool:
        return bool(self.kind)

    @property
    def needs_gpu(self) -> bool:
        """Dolby Vision without an HDR10/HLG base layer: only libplacebo gets the colours right."""
        return self.kind == "Dolby Vision" and self.dv_compat in (0, -1)

    def label(self) -> str:
        if not self.kind:
            return "Not HDR"
        parts = [self.kind + (f" (profile {self.dv_profile})" if self.dv_profile else "")]
        if self.mastering_nits:
            parts.append(f"mastered for {self.mastering_nits:g} nits")
        if self.max_cll:
            parts.append(f"brightest {self.max_cll} nits")
        return " · ".join(parts)


def _ratio(value: object) -> float:
    try:
        text = str(value)
        if "/" in text:
            a, b = text.split("/", 1)
            return float(a) / float(b) if float(b) else 0.0
        return float(text)
    except (TypeError, ValueError):
        return 0.0


def _read_side_data(entries: object, out: HdrInfo) -> bool:
    """Fill *out* from ffprobe side data; True when HDR10+ metadata was seen."""
    plus = False
    for sd in ff.json_objects(entries):
        kind = str(sd.get("side_data_type", ""))
        if kind.startswith("DOVI configuration"):
            out.dv_profile = int(sd.get("dv_profile") or 0)
            out.dv_compat = int(sd.get("dv_bl_signal_compatibility_id", -1) or 0)
        elif kind.startswith("Dolby Vision"):
            out.dv_profile = out.dv_profile or -1
        elif kind.startswith("Mastering display"):
            out.mastering_nits = out.mastering_nits or round(_ratio(sd.get("max_luminance")), 1)
        elif kind.startswith("Content light level"):
            out.max_cll = out.max_cll or int(sd.get("max_content") or 0)
            out.max_fall = out.max_fall or int(sd.get("max_average") or 0)
        elif "2094-40" in kind or "HDR10+" in kind:
            plus = True
    return plus


def first_frame_side_data(path: str) -> list[dict[str, Any]]:
    try:
        r = ff.capture(
            [
                ff.ffprobe_path(),
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-read_intervals",
                "%+#1",
                "-show_frames",
                "-show_entries",
                "frame=side_data_list",
                "-of",
                "json",
                path,
            ],
            timeout=30,
        )
        frames = ff.json_objects(ff.json_object(json.loads(r.stdout or "{}")).get("frames"))
        return ff.json_objects(frames[0].get("side_data_list")) if frames else []
    except (OSError, ValueError):
        return []


def inspect(info: ff.MediaInfo, path: str | None = None) -> HdrInfo:
    v = info.video
    out = HdrInfo()
    if v is None:
        return out
    out.transfer = v.color_transfer or ""
    plus = _read_side_data(v.raw.get("side_data_list"), out)
    if path:
        plus = _read_side_data(first_frame_side_data(path), out) or plus
    if out.dv_profile:
        out.kind = "Dolby Vision"
        if out.dv_profile < 0:
            out.dv_profile = 0
    elif out.transfer == "smpte2084":
        out.kind = "HDR10+" if plus else "HDR10"
    elif out.transfer == "arib-std-b67":
        out.kind = "HLG"
    return out


def look_filter(brightness: float = 0.0, saturation: float = 1.0) -> str:
    """A last touch to the converted picture: *brightness* (-0.5..0.5) lifts or lowers the
    mid-tones - black stays black and white stays white - and *saturation* (0.5..1.5) gives
    more or less colour.  "" when both are left alone.  Works on 8- and 10-bit YUV."""
    opts: list[str] = []
    if abs(brightness) >= 0.005:
        opts.append(f"y={fl.filter_value(f'gammaval({2**-brightness:.4f})')}")
    if abs(saturation - 1.0) >= 0.005:
        mid = "(minval+maxval)/2"
        chroma = fl.filter_value(f"clip((val-{mid})*{saturation:.4f}+{mid},minval,maxval)")
        opts += [f"u={chroma}", f"v={chroma}"]
    return "lutyuv=" + ":".join(opts) if opts else ""


def sdr_chain(
    *,
    gpu: bool,
    curve: str = "bt2390",
    out_fmt: str = "yuv420p",
    adaptive: bool = True,
    assume: str = "",
    brightness: float = 0.0,
    saturation: float = 1.0,
) -> str:
    """Filter chain HDR -> SDR BT.709 (GPU needs ``-init_hw_device vulkan`` before the input),
    with :func:`look_filter`'s *brightness* and *saturation* last."""
    _label, pl_curve, cpu_curve = CURVES.get(curve, CURVES["bt2390"])
    look = look_filter(brightness, saturation)
    if not gpu:
        chain = fl.hdr_to_sdr_chain(method=cpu_curve, out_fmt=out_fmt, assume=assume)
    else:
        chain = (
            f"{fl.HDR_INPUTS.get(assume, '')}libplacebo=tonemapping={pl_curve}:"
            "gamut_mode=perceptual:colorspace=bt709:color_primaries=bt709:color_trc=bt709:"
            f"range=tv:format={out_fmt}:peak_detect={1 if adaptive else 0}:apply_dolbyvision=1,"
            f"{fl.STRIP_HDR}"
        )
    return f"{chain},{look}" if look else chain
