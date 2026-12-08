"""core/ops/quick_choices.py - the choices of the All-in-One Builder's "Quick
adjustments" step (its command is core/ops/all_in_one.py): sizes, scalers,
frame rates and where a caption goes.  The labels are the ones 1.4 saved in
recipes."""

from __future__ import annotations

from core.i18n import Choices

#: size presets: what the drop-down shows -> (width, height); None = type your own
RES_PRESETS: Choices[tuple[int, int] | None] = Choices(
    "all_in_one.res_presets",
    {
        "7680x4320 (8K)": (7680, 4320),
        "3840x2160 (4K UHD)": (3840, 2160),
        "2560x1440 (QHD/2K)": (2560, 1440),
        "1920x1080 (Full HD)": (1920, 1080),
        "1280x720 (HD)": (1280, 720),
        "854x480 (SD)": (854, 480),
        "640x360 (360p)": (640, 360),
        "Custom…": None,
    },
)
SCALE_ALGO = Choices(
    "all_in_one.scale_algo",
    {
        "Lanczos (best downscale)": "lanczos",
        "Lanczos4 (best upscale)": "lanczos",
        "Bicubic": "bicubic",
        "Bilinear (fastest)": "bilinear",
        "Nearest (pixel art)": "neighbor",
    },
)
FPS_VALS = ("23.976", "24", "25", "29.97", "30", "48", "50", "59.94", "60", "120")
TEXT_POSITIONS = Choices(
    "all_in_one.text_positions",
    {  # (x, y) drawtext expressions; margins scale with the frame
        "Bottom Centre": ("(w-text_w)/2", "h-text_h-h*0.04"),
        "Top Centre": ("(w-text_w)/2", "h*0.04"),
        "Bottom Left": ("w*0.03", "h-text_h-h*0.04"),
        "Bottom Right": ("w-text_w-w*0.03", "h-text_h-h*0.04"),
        "Centre": ("(w-text_w)/2", "(h-text_h)/2"),
        "Top Left": ("w*0.03", "h*0.04"),
        "Top Right": ("w-text_w-w*0.03", "h*0.04"),
    },
)
