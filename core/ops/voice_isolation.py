"""
core/ops/voice_isolation.py - command builders for gui/pages/audio/voice_isolation.py (also used by core/cli/).

Pure functions: values in, FFmpeg arguments out - no widgets, no window.
"""

from __future__ import annotations

from core import filters as fl
from core.paths import resource_path


def models_dir() -> str:
    return resource_path("assets", "models", "rnnoise")


def denoise_filter(
    method: str,
    *,
    model: str = "",
    blend: float = 0.0,
    floor_db: float = -30,
    reduction_db: float = 12,
    strength: float = 0.00015,
    rumble: bool = True,
    removed: bool = False,
) -> str:
    """The clean-up filter; with *removed*, what it takes away instead (the noise
    alone, rumble included), to check that no voice goes with it."""
    parts = ["highpass=f=80"] if rumble and not removed else []
    if method == "neural":
        mix = -(1.0 - blend) if removed else 1.0 - blend
        parts.append(f"arnndn=model={fl.filter_path(model)}:mix={mix:.2f}")
    elif method == "nlm":
        parts.append(f"anlmdn=s={strength:g}" + (":o=n" if removed else ""))
    else:
        mode = ":om=n" if removed else ""
        parts.append(f"afftdn=nf={floor_db:g}:nr={reduction_db:g}:tn=1{mode}")
    return ",".join(parts)
