"""
core/ops/audio_span.py - an audio effect heard only between two times: the
sound is split, one copy goes through the effect, and the two are cross-faded
by time (short ramps at the edges, so there are no clicks).  Used by the Voice
Changer and the Laugh Track Remover.

The result is one ``-af`` graph (one input, one output), so it drops into any
command that takes a filter chain, and every timestamp stays the source's
(an effect that learns from a moment, such as a noise sample, still finds it).
"""

from __future__ import annotations

RAMP = 0.05  # seconds the effect takes to come in and go out


def weight(start: float, end: float | None, ramp: float = RAMP) -> str:
    """An expression of t: 1 between *start* and *end* (None: to the end), 0
    outside, ramping over *ramp* seconds just inside each edge."""
    if end is None:
        return f"clip((t-{start:.3f})/{ramp:g},0,1)"
    return f"clip(min(t-{start:.3f},{end:.3f}-t)/{ramp:g},0,1)"


def only_between(
    chain: str,
    start: float,
    end: float | None,
    *,
    rate: int,
    layout: str = "",
    tag: str = "span",
) -> str:
    """*chain* applied between *start* and *end* only (the rest left as it is).

    *rate* is the source's sample rate: the effect's copy is brought back to it,
    so a filter that resamples can't pull the whole mix down to its rate.
    *layout* ("stereo"...) when the effect changes the channels: both copies are
    made that.  *tag* keeps the inner labels apart from other graphs'."""
    if not chain or chain == "anull":
        return "anull"
    w = weight(start, end)
    fmt = f"aformat=channel_layouts={layout}," if layout else ""
    small = "asetnsamples=n=256:p=0"  # the level follows the ramp closely
    return (
        f"{small},asplit=2[{tag}_dry][{tag}_wet];"
        f"[{tag}_wet]{chain},aresample={rate},{fmt}{small},"
        f"volume='{w}':eval=frame[{tag}_w];"
        f"[{tag}_dry]{fmt}volume='1-{w}':eval=frame[{tag}_d];"
        f"[{tag}_d][{tag}_w]amix=inputs=2:normalize=0:duration=first"
    )


def shifted(start: float, end: float | None, by: float) -> tuple[float, float | None]:
    """The span moved *by* seconds earlier (for a preview that starts *by* in)."""
    return start - by, None if end is None else end - by
