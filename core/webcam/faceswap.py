"""
core/webcam/faceswap.py - Face Replacer: one face in a video (chosen by a
click) swapped, frame after frame, for the face from the camera - warped to
its angle and shape, coloured to its light, blended in at the edges.  The
camera face's mouth and eyes move as the person talks, so the video's face
does too.

Faces come from core/vision/faces.py (478-point mesh).  A coarse set of
those points is triangulated once; each triangle of the camera face is
warped onto the same triangle of the video face.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import numpy.typing as npt

from core.vision import cv2, faces

Image = npt.NDArray[np.uint8]
Floats = npt.NDArray[np.float32]
_np: Any = np

#: the mesh points used: the outline, brows, eyes, nose and mouth (enough to
#: carry the expression; far fewer triangles than all 478)
POINTS: tuple[int, ...] = tuple(
    dict.fromkeys(
        faces.FACE_OVAL
        + faces.LEFT_BROW
        + faces.RIGHT_BROW
        + faces.LEFT_EYE[::2]
        + faces.RIGHT_EYE[::2]
        + faces.LIPS[::2]
        + faces.INNER_LIPS[::2]
        + (1, 4, 5, 6, 168, 197, 195, 98, 327)  # the nose
    )
)


def _triangles(points: Floats) -> list[tuple[int, int, int]]:
    """Delaunay triangles over *points* (indices into it)."""
    cv = cv2()
    x0, y0 = points.min(axis=0) - 10
    x1, y1 = points.max(axis=0) + 10
    sub = cv.Subdiv2D((int(x0), int(y0), int(x1 - x0) + 1, int(y1 - y0) + 1))
    for p in points:
        sub.insert((float(p[0]), float(p[1])))
    index = {(round(float(p[0]), 1), round(float(p[1]), 1)): i for i, p in enumerate(points)}
    out: list[tuple[int, int, int]] = []
    for t in sub.getTriangleList():
        corners = [index.get((round(float(t[k]), 1), round(float(t[k + 1]), 1))) for k in (0, 2, 4)]
        if None not in corners:
            a, b, c = corners
            out.append((int(a or 0), int(b or 0), int(c or 0)))
    return out


@dataclass
class FaceReplacer:
    """Swaps the face nearest *target* (x, y as shares of the frame) for the
    camera's face; the target follows that face as it moves."""

    target: tuple[float, float] = (0.5, 0.4)
    smooth_edges: bool = True
    colour_match: bool = True
    _tris: list[tuple[int, int, int]] = field(
        default_factory=list[tuple[int, int, int]], init=False
    )
    _finder: faces.FaceFinder | None = field(default=None, init=False)

    def pick(self, frame: Image, found: list[faces.Face]) -> faces.Face | None:
        """The face being replaced in *frame* (and remember where it is now)."""
        h, w = frame.shape[:2]
        tx, ty = self.target[0] * w, self.target[1] * h
        near = min(
            found, key=lambda f: math.hypot(f.centre[0] - tx, f.centre[1] - ty), default=None
        )
        if near is None or math.hypot(near.centre[0] - tx, near.centre[1] - ty) > max(w, h) * 0.25:
            return None
        self.target = (near.centre[0] / w, near.centre[1] / h)
        return near

    def apply(
        self, frame: Image, me: faces.Face, my_frame: Image, found: list[faces.Face] | None = None
    ) -> Image:
        """*frame* with its chosen face replaced by *me* (from *my_frame*)."""
        if me.mesh is None:
            return frame
        if found is None:
            if self._finder is None:
                self._finder = faces.FaceFinder(mesh=True, smooth=0.4)
            found = self._finder.find(frame)
        them = self.pick(frame, found)
        if them is None or them.mesh is None:
            return frame
        src = me.mesh[list(POINTS)]
        dst = them.mesh[list(POINTS)]
        if not self._tris:
            self._tris = _triangles(src)
        return self._paste(frame, my_frame, src, dst)

    def _paste(self, frame: Image, mine: Image, src: Floats, dst: Floats) -> Image:
        cv = cv2()
        h, w = frame.shape[:2]
        x0, y0 = (int(max(0, v)) for v in dst.min(axis=0) - 4)
        x1, y1 = int(min(w, dst[:, 0].max() + 5)), int(min(h, dst[:, 1].max() + 5))
        if x1 - x0 < 12 or y1 - y0 < 12:
            return frame
        warped = np.zeros((y1 - y0, x1 - x0, 3), dtype=np.uint8)
        local = dst - np.asarray([x0, y0], dtype=np.float32)
        for a, b, c in self._tris:
            self._triangle(mine, warped, src[[a, b, c]], local[[a, b, c]])
        mask = np.zeros((y1 - y0, x1 - x0), dtype=np.uint8)
        hull = cv.convexHull(np.round(local).astype(np.int32))
        cv.fillConvexPoly(mask, hull, 255)
        mask = cv.erode(mask, np.ones((5, 5), np.uint8))
        roi = frame[y0:y1, x0:x1]
        if self.colour_match:
            warped = _match_colour(warped, roi, mask)
        if self.smooth_edges and mask.any():
            centre = (x0 + (x1 - x0) // 2, y0 + (y1 - y0) // 2)
            try:
                full = np.zeros_like(frame)
                full[y0:y1, x0:x1] = warped
                big = np.zeros(frame.shape[:2], dtype=np.uint8)
                big[y0:y1, x0:x1] = mask
                out: Image = cv.seamlessClone(full, frame, big, centre, cv.NORMAL_CLONE)
                return out
            except cv.error:
                pass
        soft = cv.GaussianBlur(mask, (15, 15), 0).astype(np.float32)[:, :, None] / 255
        frame = frame.copy()
        frame[y0:y1, x0:x1] = np.rint(roi * (1 - soft) + warped * soft).astype(np.uint8)
        return frame

    @staticmethod
    def _triangle(src_img: Image, out: Image, s: Floats, d: Floats) -> None:
        """Warp triangle *s* of *src_img* onto triangle *d* of *out* (in place)."""
        cv = cv2()
        sx, sy, sw, sh = cv.boundingRect(np.round(s).astype(np.int32))
        dx, dy, dw, dh = cv.boundingRect(np.round(d).astype(np.int32))
        if sw <= 0 or sh <= 0 or dw <= 0 or dh <= 0:
            return
        ih, iw = src_img.shape[:2]
        oh, ow = out.shape[:2]
        if sx < 0 or sy < 0 or sx + sw > iw or sy + sh > ih:
            return
        dx1, dy1 = min(ow, dx + dw), min(oh, dy + dh)
        dx, dy = max(0, dx), max(0, dy)
        if dx1 <= dx or dy1 <= dy:
            return
        m = cv.getAffineTransform(
            (s - np.asarray([sx, sy], dtype=np.float32)).astype(np.float32),
            (d - np.asarray([dx, dy], dtype=np.float32)).astype(np.float32),
        )
        patch = cv.warpAffine(
            src_img[sy : sy + sh, sx : sx + sw],
            m,
            (dx1 - dx, dy1 - dy),
            flags=cv.INTER_LINEAR,
            borderMode=cv.BORDER_REFLECT_101,
        )
        tri = np.zeros((dy1 - dy, dx1 - dx), dtype=np.uint8)
        cv.fillConvexPoly(
            tri, np.round(d - np.asarray([dx, dy], dtype=np.float32)).astype(np.int32), 1
        )
        region = out[dy:dy1, dx:dx1]
        region[tri == 1] = patch[tri == 1]


def _match_colour(face: Image, place: Image, mask: Image) -> Image:
    """*face*'s light and colour moved to those of *place* inside *mask* (Lab means and spreads)."""
    cv = cv2()
    inside = mask > 0
    if int(inside.sum()) < 30:
        return face
    a = cv.cvtColor(face, cv.COLOR_BGR2LAB).astype(np.float32)
    b = cv.cvtColor(place, cv.COLOR_BGR2LAB).astype(np.float32)
    am, asd = a[inside].mean(axis=0), a[inside].std(axis=0) + 1e-3
    bm, bsd = b[inside].mean(axis=0), b[inside].std(axis=0) + 1e-3
    moved = (a - am) * (bsd / asd) + bm
    limited = np.minimum(np.maximum(moved, np.float32(0)), np.float32(255)).astype(np.uint8)
    out: Image = cv.cvtColor(limited, cv.COLOR_LAB2BGR)
    return out
