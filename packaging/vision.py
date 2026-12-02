"""
packaging/vision.py - builds the Vision pack (core/packs.py) for a release:
the Python packages (wheels unpacked) and the AI models, every download
pinned by its SHA-256.

    python packaging/vision.py --fetch          # download everything to build/vision-cache
    python packaging/vision.py --pack linux DIR  # assemble DIR/vision (and DIR/vision.tar.xz)

Every model has a permissive licence (MIT or Apache-2.0); LICENSES.txt in the
pack names each one and where it came from.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import lzma
import os
import shutil
import sys
import tarfile
import time
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "build", "vision-cache")
sys.path.insert(0, ROOT)
from core.packs import VERSIONS, VISION  # noqa: E402

PYPI = "https://files.pythonhosted.org/packages/"
#: platform -> [(wheel file, url, sha256)]
WHEELS = {
    "linux": [
        (
            "numpy-2.5.5-cp314-cp314-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl",
            PYPI + "a4/1f/fcdce1061fba2bfb2e9bfda01fbd8132d5f7522a4f7c8e2b2f629d54ee38/",
            "c48960d420e90cf305cb1fde0d4e6082cc90512cda87a9acf0b6e04e91cf4abe",
        ),
        (
            "opencv_contrib_python_headless-5.1.0.95-cp37-abi3-manylinux2014_x86_64.manylinux_2_17_x86_64.whl",
            PYPI + "e9/9b/0f640c00fb155b1e604ba6a6875c261f35cd2b1add7c8c9d44ed39a02e45/",
            "ec275b897ba02a39fcf586e562225fdfa0e3829467667b369c1563d1c10db8cf",
        ),
        (
            "onnxruntime-1.32.0-cp314-cp314-manylinux_2_28_x86_64.whl",
            PYPI + "94/b5/cd55e7f1dfcf2e5fbf3a6915a8c6b4cf81df091e81de2db40e58357ffba4/",
            "48b878f9551d465aa79ee94ecaf49a1f6b5d27f2975efa775ded374db14d0af1",
        ),
    ],
    "windows": [
        (
            "numpy-2.5.5-cp314-cp314-win_amd64.whl",
            PYPI + "74/e2/494516771374b43060c1b778b371cba53d576abd3aee1275eecd73896e3b/",
            "20145b11776d2f7570cd61351b156a51d3a341822282095baa819d87272bc710",
        ),
        (
            "opencv_contrib_python_headless-5.1.0.95-cp37-abi3-win_amd64.whl",
            PYPI + "1b/d6/5b8a1bc12548f42c6a2922c84b49d2afed735f39b27f14483a33736e7d61/",
            "9d9c1f0592c70377d510d436ec246432177cb02f4eee1c6d09fc89661bb133a9",
        ),
        (
            "onnxruntime-1.32.0-cp314-cp314-win_amd64.whl",
            PYPI + "da/50/bcc038601b4c044f07925ac11dc04e8ad4bbea87db9b4b3a2ac0823c6ddb/",
            "2b08ee990d00ab2ee129c5e039f7339963335a4d76f5bd22bfb4f896ae1cec0a",
        ),
    ],
}
HF = "https://huggingface.co/"
#: (file in the pack, url, sha256, licence, what it is)
MODELS = [
    (
        "face_detection_yunet_2023mar.onnx",
        HF
        + "opencv/opencv_zoo/resolve/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
        "MIT",
        "YuNet face detector (OpenCV Zoo)",
    ),
    (
        "face_landmarks.onnx",
        HF + "fernandotonon/QtMeshEditor-facemesh-onnx/resolve/main/face_landmarks.onnx",
        "d16e5a55e6a480284d468ee32469692464049518c311662ab3956681de31e3e9",
        "Apache-2.0",
        "Google MediaPipe Face Mesh V2 (478 landmarks), as ONNX",
    ),
    (
        "modnet.onnx",
        HF + "Xenova/modnet/resolve/main/onnx/model.onnx",
        "07c308cf0fc7e6e8b2065a12ed7fc07e1de8febb7dc7839d7b7f15dd66584df9",
        "Apache-2.0",
        "MODNet portrait matting (people cut-out), as ONNX",
    ),
    (
        "isnet-general-use.onnx",
        "https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx",
        "60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a",
        "Apache-2.0",
        "IS-Net (DIS) general background removal, as ONNX (rembg)",
    ),
    (
        "object_tracking_vittrack_2023sep.onnx",
        HF
        + "opencv/opencv_zoo/resolve/main/models/object_tracking_vittrack/object_tracking_vittrack_2023sep.onnx",
        "2990f0b7cd44d92afa48cd97db6de7be113fc1d9594fddb74e2725c10478e91d",
        "Apache-2.0",
        "VitTrack object tracker (OpenCV Zoo)",
    ),
    (
        "yamnet.onnx",
        HF + "andrelgomes/yamnet-onnx/resolve/main/yamnet.onnx",
        "1510041dce24a2e9e84ec546807ac408ae496da6d1ed41bc3ccba649623f8e19",
        "Apache-2.0",
        "Google YAMNet sound events (AudioSet, 521 classes), as ONNX",
    ),
    (
        "yamnet_class_map.csv",
        "https://raw.githubusercontent.com/tensorflow/models/master/research/audioset/yamnet/yamnet_class_map.csv",
        "cdf24d193e196d9e95912a2667051ae203e92a2ba09449218ccb40ef787c6df2",
        "Apache-2.0",
        "YAMNet's class names (TensorFlow Models)",
    ),
]
#: inside the unpacked wheels, never needed by the app
DROP_DIRS = (
    "/tests/",
    "/testing/",
    "/include/",
    "/__pycache__/",
    "/cv2/data/",  # Haar cascades: YuNet finds faces
    "/onnxruntime/transformers/",
    "/onnxruntime/quantization/",
    "/onnxruntime/tools/",
)
DROP_ENDINGS = (".pyi", ".a", ".lib", ".h", ".hpp", ".pxd")


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(name: str, url: str, digest: str) -> str:
    """*name* in the cache, downloaded if need be, its SHA-256 checked."""
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, name)
    if not os.path.isfile(path) or sha256(path) != digest:
        print(f"  downloading {name}")
        with urllib.request.urlopen(url, timeout=120) as r, open(path + ".part", "wb") as f:
            shutil.copyfileobj(r, f)
        os.replace(path + ".part", path)
    got = sha256(path)
    if got != digest:
        raise SystemExit(f"{name}: SHA-256 {got} is not the pinned {digest}")
    return path


def fetch_all() -> None:
    for plat in WHEELS:
        for name, base, digest in WHEELS[plat]:
            fetch(name, base + name, digest)
    for name, url, digest, _lic, _what in MODELS:
        fetch(name, url, digest)


def _keep(member: str) -> bool:
    m = "/" + member
    return not any(d in m for d in DROP_DIRS) and not m.endswith(DROP_ENDINGS)


def build(plat: str, out_dir: str) -> str:
    """Assemble ``out_dir/vision`` for *plat*; its path."""
    target = os.path.join(out_dir, VISION)
    shutil.rmtree(target, ignore_errors=True)
    site = os.path.join(target, "site")
    os.makedirs(site)
    for name, base, digest in WHEELS[plat]:
        with zipfile.ZipFile(fetch(name, base + name, digest)) as z:
            for info in z.infolist():
                if _keep(info.filename):
                    z.extract(info, site)
                    if (
                        plat == "linux" and info.filename.endswith((".so", ".so.1"))
                    ) or ".so." in info.filename:
                        os.chmod(os.path.join(site, info.filename), 0o755)
    models = os.path.join(target, "models")
    os.makedirs(models)
    lines = ["The Vision pack of FFmpeg Workbench holds these, each under its own licence:", ""]
    for name, url, digest, lic, what in MODELS:
        shutil.copy2(fetch(name, url, digest), os.path.join(models, name))
        lines.append(f"{name}: {what} - {lic} - {url}")
    lines += ["", "Python packages (licences inside site/*.dist-info):"]
    lines += [f"  {name}" for name, _b, _d in WHEELS[plat]]
    with open(os.path.join(target, "LICENSES.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(target, "VERSION"), "w", encoding="utf-8") as f:
        f.write(VERSIONS[VISION] + "\n")
    return target


def archive(folder: str) -> str:
    """``vision.tar.xz`` (+ ``.sha256``) beside *folder*: the portable copies' form."""
    out = folder + ".tar.xz"
    mtime = int(os.environ.get("SOURCE_DATE_EPOCH", time.time()))
    with lzma.open(out, "wb", preset=6 | lzma.PRESET_EXTREME, format=lzma.FORMAT_XZ) as xz:
        raw = io.BufferedWriter(xz)  # type: ignore[arg-type]
        with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as tf:
            for root, dirs, files in os.walk(folder):
                dirs.sort()
                for fname in sorted(files):
                    path = os.path.join(root, fname)
                    info = tf.gettarinfo(path, os.path.relpath(path, folder))
                    info.uid = info.gid = 0
                    info.uname = info.gname = ""
                    info.mtime = mtime
                    with open(path, "rb") as f:
                        tf.addfile(info, f)
        raw.flush()
    with open(out + ".sha256", "w", encoding="utf-8") as f:
        f.write(f"{sha256(out)}  {os.path.basename(out)}\n")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--pack", nargs=2, metavar=("PLATFORM", "DIR"))
    ap.add_argument("--archive", action="store_true", help="also make the .tar.xz")
    a = ap.parse_args(argv)
    if a.fetch:
        fetch_all()
    if a.pack:
        folder = build(a.pack[0], a.pack[1])
        print(folder)
        if a.archive:
            print(archive(folder))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
