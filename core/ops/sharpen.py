"""
core/ops/sharpen.py - command builders for gui/pages/visuals/sharpen.py (also used by core/cli/).

Pure functions: values in, FFmpeg arguments out - no widgets, no window.
"""

from __future__ import annotations


def sharpen_chain(method: str, amount: float, radius: int = 5) -> str:
    """*amount* 0..1, *radius* odd 3..13 (unsharp only)."""
    a = max(0.0, min(1.0, amount))
    if method == "unsharp":
        r = max(3, min(13, int(radius) | 1))
        return f"unsharp={r}:{r}:{a * 2.5:.2f}:{r}:{r}:0"
    if method == "clarity":
        return f"unsharp=13:13:{a * 1.2:.2f}:5:5:0"
    return f"cas=strength={a:.2f}"


#: where the picture has edges, as a soft mask: smoothed first so grain doesn't
#: count, the edges' strength above a small threshold, the mask's own edge feathered
EDGE_MASK = (
    "gblur=sigma=2,sobel=planes=1,"
    "lutyuv=y=clip((val-10*maxval/255)*10\\,0\\,maxval),gblur=sigma=1.5:planes=1"
)


def edges_only(chain: str, only_edges: bool) -> str:
    """*chain* applied only where the picture has edges, when *only_edges*:
    flat areas - skin, sky, walls - and the grain in them are left as they
    were, so sharpening doesn't make noise worse.  (The brightness only; the
    colour is kept as it was.)"""
    if not only_edges:
        return chain
    return (
        f"split=3[sha][shb][shc];[shb]{chain}[shs];[shc]{EDGE_MASK}[shm];"
        "[sha][shs][shm]maskedmerge=planes=1"
    )
