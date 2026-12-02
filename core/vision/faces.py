"""
core/vision/faces.py - faces in a picture: where they are, and (with the
478-point face mesh) where every feature is, which way the head tilts,
whether the mouth is open and the eyes shut.

YuNet (OpenCV) finds the faces; MediaPipe's Face Mesh V2 then reads each
face, cut out square and turned upright by its eyes.  Pictures are BGR
NumPy arrays, as OpenCV uses.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import numpy.typing as npt

from core import packs
from core.vision import cv2, session

Image = npt.NDArray[np.uint8]
Points = npt.NDArray[np.float32]

MESH_SIZE = 256
DETECT_SIDE = 640  # pictures are searched for faces at most this big
#: MediaPipe face-mesh landmarks used here
FACE_OVAL = (
    10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377,
    152, 148, 176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109,
)  # fmt: skip
LEFT_EYE = (33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246)
RIGHT_EYE = (263, 249, 390, 373, 374, 380, 381, 382, 362, 398, 384, 385, 386, 387, 388, 466)
LEFT_BROW = (70, 63, 105, 66, 107, 55, 65, 52, 53, 46)
RIGHT_BROW = (300, 293, 334, 296, 336, 285, 295, 282, 283, 276)
LIPS = (61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185)
INNER_LIPS = (
    78,
    95,
    88,
    178,
    87,
    14,
    317,
    402,
    318,
    324,
    308,
    415,
    310,
    311,
    312,
    13,
    82,
    81,
    80,
    191,
)
FOREHEAD, CHIN, NOSE_TIP = 10, 152, 1
EYE_OUTER = (33, 263)  # the outer corners: on the picture's left, then right
LEFT_CHEEK, RIGHT_CHEEK = 234, 454
LIP_TOP, LIP_BOTTOM, MOUTH_LEFT, MOUTH_RIGHT = 13, 14, 78, 308
EYE_LIDS = ((159, 145, 33, 133), (386, 374, 362, 263))  # upper, lower, corner, corner


@dataclass
class Face:
    """One face: its box, five points from the detector (eyes, nose, mouth
    corners) and - when the mesh ran - all 478 landmarks, in picture pixels."""

    box: tuple[float, float, float, float]  # x, y, w, h
    score: float
    five: Points
    mesh: Points | None = None
    extra: dict[str, float] = field(default_factory=dict[str, float])

    @property
    def eyes(self) -> tuple[tuple[float, float], tuple[float, float]]:
        """(the eye on the picture's left, the one on its right)."""
        a, b = self.five[0], self.five[1]
        first, second = (a, b) if a[0] <= b[0] else (b, a)
        return (float(first[0]), float(first[1])), (float(second[0]), float(second[1]))

    @property
    def roll(self) -> float:
        """How far the head leans, in degrees (clockwise in the picture): from
        the outer eye corners of the mesh, else the detector's eye points."""
        if self.mesh is not None:
            (x1, y1), (x2, y2) = self.point(EYE_OUTER[0]), self.point(EYE_OUTER[1])
        else:
            (x1, y1), (x2, y2) = self.eyes
        return math.degrees(math.atan2(y2 - y1, x2 - x1))

    @property
    def eye_distance(self) -> float:
        (x1, y1), (x2, y2) = self.eyes
        return math.hypot(x2 - x1, y2 - y1)

    @property
    def centre(self) -> tuple[float, float]:
        x, y, w, h = self.box
        return x + w / 2, y + h / 2

    def point(self, index: int) -> tuple[float, float]:
        """Mesh landmark *index* (the box's centre when there is no mesh)."""
        if self.mesh is None:
            return self.centre
        p = self.mesh[index]
        return float(p[0]), float(p[1])

    @property
    def mouth_open(self) -> float:
        """Lip gap / mouth width: about 0 closed, 0.3+ wide open."""
        if self.mesh is None:
            return 0.0
        gap = _dist(self.point(LIP_TOP), self.point(LIP_BOTTOM))
        width = _dist(self.point(MOUTH_LEFT), self.point(MOUTH_RIGHT))
        return gap / width if width > 1 else 0.0

    @property
    def eyes_open(self) -> float:
        """Lid gap / eye width, both eyes averaged: ~0.3 open, under 0.12 shut."""
        if self.mesh is None:
            return 0.3
        ratios: list[float] = []
        for up, low, c1, c2 in EYE_LIDS:
            width = _dist(self.point(c1), self.point(c2))
            ratios.append(_dist(self.point(up), self.point(low)) / width if width > 1 else 0.3)
        return sum(ratios) / len(ratios)


def _dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _angle(a: Points, b: Points) -> float:
    return math.degrees(math.atan2(float(b[1] - a[1]), float(b[0] - a[0])))


class FaceFinder:
    """Finds faces in pictures of one size after another (a video, the camera).

    *mesh*: also read every landmark (needed for stickers that react, beauty
    and masks; about 5 ms a face).  *smooth* (0..1) steadies the points
    from one picture to the next, so stickers don't jitter."""

    def __init__(self, *, mesh: bool = True, min_score: float = 0.7, smooth: float = 0.0) -> None:
        self._cv = cv2()
        self._detector: Any = None
        self._size = (0, 0)
        self.min_score = min_score
        self.mesh = mesh
        self.smooth = smooth
        self._previous: list[Face] = []

    def _detect(self, image: Image) -> Any:
        """YuNet's rows for *image*, in its own pixels.  YuNet sees faces up to
        about 300 pixels, so a big picture is looked at shrunk to DETECT_SIDE
        (quicker too), and the answers scaled back."""
        h, w = image.shape[:2]
        scale = min(1.0, DETECT_SIDE / max(w, h))
        small = image
        if scale < 1:
            small = self._cv.resize(
                image, (round(w * scale), round(h * scale)), interpolation=self._cv.INTER_AREA
            )
        sh, sw = small.shape[:2]
        if self._detector is None:
            self._detector = self._cv.FaceDetectorYN.create(
                packs.model("face_detection_yunet_2023mar.onnx"),
                "",
                (sw, sh),
                self.min_score,
                0.3,
                20,
            )
        if (sw, sh) != self._size:
            self._detector.setInputSize((sw, sh))
            self._size = (sw, sh)
        _ok, found = self._detector.detect(small)
        if found is None or scale >= 1:
            return found
        found = found.copy()
        found[:, :14] /= scale
        return found

    def find(self, image: Image) -> list[Face]:
        """Every face in *image*, biggest first."""
        found = self._detect(image)
        faces: list[Face] = []
        if found is not None:
            for row in found:
                five = np.asarray(row[4:14], dtype=np.float32).reshape(5, 2)
                faces.append(
                    Face(
                        (float(row[0]), float(row[1]), float(row[2]), float(row[3])),
                        float(row[14]),
                        five,
                    )
                )
        faces.sort(key=lambda f: -f.box[2] * f.box[3])
        if self.mesh:
            for f in faces:
                f.mesh = self._landmarks(image, f)
        if self.smooth > 0:
            self._steady(faces)
        self._previous = faces
        return faces

    def _landmarks(self, image: Image, face: Face) -> Points | None:
        """The 478 mesh points of *face*.  The face is cut out square and turned
        upright by its eyes; when the mesh then shows the head leaning more
        than the detector thought, it is read once more, turned by that."""
        pts = self._mesh_at(image, face, face.roll)
        if pts is None:
            return None
        lean = _angle(pts[EYE_OUTER[0]], pts[EYE_OUTER[1]])
        if abs(lean - face.roll) > 6:
            again = self._mesh_at(image, face, lean)
            pts = again if again is not None else pts
        return pts

    def _mesh_at(self, image: Image, face: Face, roll: float) -> Points | None:
        cx, cy = face.centre
        side = max(face.box[2], face.box[3]) * 1.6
        m = self._cv.getRotationMatrix2D((cx, cy), roll, MESH_SIZE / side)
        m[0, 2] += MESH_SIZE / 2 - cx
        m[1, 2] += MESH_SIZE / 2 - cy
        crop = self._cv.warpAffine(image, m, (MESH_SIZE, MESH_SIZE), flags=self._cv.INTER_LINEAR)
        rgb = crop[:, :, ::-1].astype(np.float32) / 255.0
        net = session("face_landmarks.onnx")
        out = net.run(None, {net.get_inputs()[0].name: rgb[None]})
        presence = float(np.asarray(out[1]).reshape(-1)[0])
        if presence < -2.0:  # the model's logit: no face in the crop
            return None
        pts = np.asarray(out[0], dtype=np.float32).reshape(-1, 3)[:, :2]
        back = self._cv.invertAffineTransform(m)
        turned: Points = (pts @ back[:, :2].T + back[:, 2]).astype(np.float32)
        return turned

    def _steady(self, faces: list[Face]) -> None:
        """Blend each face's points with the same face a moment ago."""
        a = self.smooth
        for f in faces:
            near = min(
                self._previous,
                key=lambda p: _dist(p.centre, f.centre),
                default=None,
            )
            if near is None or _dist(near.centre, f.centre) > f.box[2] * 0.5:
                continue
            f.five = (a * near.five + (1 - a) * f.five).astype(np.float32)
            if f.mesh is not None and near.mesh is not None:
                f.mesh = (a * near.mesh + (1 - a) * f.mesh).astype(np.float32)
            f.box = tuple(a * p + (1 - a) * q for p, q in zip(near.box, f.box, strict=True))  # type: ignore[assignment]


def region_mask(
    shape: tuple[int, ...], face: Face, *, feather: float = 0.0
) -> npt.NDArray[np.float32]:
    """The skin of *face* as a 0..1 mask: the face outline without the eyes,
    brows and lips, edges softened by *feather* (a share of the face width)."""
    cv = cv2()
    h, w = shape[:2]
    mask = np.zeros((h, w), dtype=np.uint8)
    if face.mesh is None:
        x, y, bw, bh = face.box
        cv.ellipse(
            mask, (int(x + bw / 2), int(y + bh / 2)), (int(bw / 2), int(bh / 2)), 0, 0, 360, 255, -1
        )
    else:

        def poly(idx: tuple[int, ...]) -> Any:
            return np.round(face.mesh[list(idx)]).astype(np.int32)  # type: ignore[index]

        cv.fillPoly(mask, [poly(FACE_OVAL)], 255)
        cv.fillPoly(mask, [poly(p) for p in (LEFT_EYE, RIGHT_EYE, LEFT_BROW, RIGHT_BROW, LIPS)], 0)
    out = mask.astype(np.float32) / 255.0
    if feather > 0:
        k = max(3, int(face.box[2] * feather) | 1)
        out = cv.GaussianBlur(out, (k, k), 0)
    return out
