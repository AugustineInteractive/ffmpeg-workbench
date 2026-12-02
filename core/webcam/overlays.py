"""
core/webcam/overlays.py - what Webcam Studio lays over the finished picture:
a title (a name strip, a caption) and a logo.  Text is drawn once by
FFmpeg's drawtext with the app's own fonts into a see-through picture, then
reused on every frame.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Final

import numpy as np
import numpy.typing as npt

from core import ffmpeg as ff
from core import filters as fl
from core import proc as _proc
from core.vision import cv2

Image = npt.NDArray[np.uint8]

#: where an overlay sits: id -> (x, y) of its centre as shares of the picture
PLACES: Final = {
    "lower_left": (0.27, 0.86),
    "lower_middle": (0.5, 0.86),
    "top_left": (0.2, 0.1),
    "top_middle": (0.5, 0.1),
    "top_right": (0.85, 0.1),
    "bottom_right": (0.85, 0.88),
}


@dataclass(frozen=True)
class Title:
    text: str = ""
    font: str = "sans"
    size: float = 0.06  # text height as a share of the picture height
    colour: str = "#FFFFFF"
    strip: str = "#000000"  # the band behind it ("" = none)
    strip_opacity: float = 0.55
    place: str = "lower_left"


@dataclass(frozen=True)
class Logo:
    path: str = ""
    size: float = 0.14  # width as a share of the picture width
    opacity: float = 0.9
    place: str = "top_right"


@lru_cache(maxsize=16)
def title_image(title: Title, height: int) -> Image | None:
    """*title* drawn see-through for a picture *height* pixels high (BGRA)."""
    if not title.text.strip():
        return None
    px = max(10, round(height * title.size))
    w = max(64, round(px * (0.62 * len(title.text) + 1.6)))
    h = round(px * 2.0)
    strip = f"{title.strip}@{title.strip_opacity:.2f}" if title.strip else "black@0"
    draw = fl.DrawText(
        text=title.text, font=title.font, fontsize=px, fontcolor=title.colour,
        x="(w-text_w)/2", y="(h-text_h)/2", shadowx=max(1, px // 18), shadowy=max(1, px // 18),
        shadowcolor="black@0.6",
    )  # fmt: skip
    graph = f"color=c={strip}:s={w}x{h},format=rgba,{draw.filter()}"
    cmd = [
        ff.ffmpeg_path(), "-hide_banner", "-nostdin", "-v", "error", "-f", "lavfi", "-i", graph,
        "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-",
    ]  # fmt: skip
    r = _proc.run(cmd, timeout=30, text=False)
    if r.returncode != 0 or not r.stdout:
        return None
    cv = cv2()
    data: bytes = r.stdout
    img = cv.imdecode(np.frombuffer(data, dtype=np.uint8), cv.IMREAD_UNCHANGED)  # type: ignore[no-untyped-call]
    out: Image | None = img
    return out


@lru_cache(maxsize=8)
def logo_image(path: str) -> Image | None:
    from core.webcam.stickers import load_custom

    return load_custom(path) if path else None


def place(
    canvas: Image, art: Image, centre: tuple[float, float], width: int, opacity: float = 1.0
) -> None:
    """BGRA *art*, *width* pixels wide, centred at *centre* (shares), onto *canvas*."""
    cv = cv2()
    h, w = canvas.shape[:2]
    k = width / max(1, art.shape[1])
    art = cv.resize(
        art, (max(1, width), max(1, round(art.shape[0] * k))), interpolation=cv.INTER_AREA
    )
    ah, aw = art.shape[:2]
    x0, y0 = round(centre[0] * w - aw / 2), round(centre[1] * h - ah / 2)
    x0, y0 = min(max(0, x0), max(0, w - aw)), min(max(0, y0), max(0, h - ah))
    sub = art[: h - y0, : w - x0]
    roi = canvas[y0 : y0 + sub.shape[0], x0 : x0 + sub.shape[1]]
    a = sub[:, :, 3:4].astype(np.float32) / 255 * opacity
    roi[:] = np.rint(roi * (1 - a) + sub[:, :, :3].astype(np.float32) * a).astype(np.uint8)


def draw(canvas: Image, title: Title, logo: Logo) -> Image:
    """The title and the logo on *canvas* (in place; returned)."""
    h, w = canvas.shape[:2]
    art = title_image(title, h)
    if art is not None:
        place(canvas, art, PLACES.get(title.place, PLACES["lower_left"]), min(w, art.shape[1]))
    pic = logo_image(logo.path)
    if pic is not None:
        place(
            canvas,
            pic,
            PLACES.get(logo.place, PLACES["top_right"]),
            round(w * logo.size),
            logo.opacity,
        )
    return canvas
