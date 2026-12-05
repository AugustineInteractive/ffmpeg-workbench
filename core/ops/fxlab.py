"""
core/ops/fxlab.py - the effect engine behind Special Effects' "Stylize" and
"Distort & time" pages (tabs/kit/effect_lab.py).

Every effect is one filter chain on one video, the same size in and out, built
from a few settings (:class:`Param`).  That one shape gives every effect the
same extras for free:

* a before/after preview (the chain is all the preview needs);
* "only between these times": :func:`chain` runs the effect on that stretch
  alone (``trim`` keeps the frames' own times) and lays it over the untouched
  video, fading it in and out when asked (``fade`` on the alpha channel);
* rendering with any encoder, the sound kept as it is.

The geq-based distortions (kaleidoscope, swirl, ripple) work out, for every
pixel, where in the picture to read it from.  geq spreads the work over every
processor core, and the formulas use plane-relative sizes (W, H), so the
colour planes of 4:2:0 video line up with the brightness plane.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Literal

#: what an effect's settings arrive as: numbers, choice codes, "#rrggbb" colours
Values = Mapping[str, float | str]

GROUPS = ("stylize", "distort")


@dataclass(frozen=True, slots=True)
class Param:
    """One setting: a number (slider *lo*..*hi*), a choice of *choices* codes, or a colour."""

    key: str
    default: float | str
    lo: float = 0.0
    hi: float = 1.0
    step: float = 0.01
    kind: Literal["number", "choice", "colour"] = "number"
    choices: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Effect:
    id: str
    group: str  # one of GROUPS
    params: tuple[Param, ...]
    build: Callable[[Values, int, int], str] = field(repr=False)  # (values, width, height)

    def defaults(self) -> dict[str, float | str]:
        return {p.key: p.default for p in self.params}

    def filter(self, values: Values, width: int, height: int) -> str:
        """The chain for *values* (missing ones take their defaults), ending at
        exactly *width* x *height* with square pixels."""
        merged: dict[str, float | str] = self.defaults()
        merged.update({k: v for k, v in values.items() if k in merged})
        for p in self.params:  # numbers stay inside their slider
            if p.kind == "number":
                merged[p.key] = min(max(float(merged[p.key]), p.lo), p.hi)
        return f"{self.build(merged, width, height)},scale={width}:{height},setsar=1"


def _n(v: float | str) -> float:
    return float(v)


def _hex(colour: float | str) -> tuple[int, int, int]:
    c = str(colour).lstrip("#")
    if len(c) != 6:
        return (255, 255, 255)
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def _geq(expr: str) -> str:
    """geq reading every plane from the place *expr* (a "p(x,y)" lookup) says,
    on 4:2:0 so all three planes share one formula in plane units."""
    return f"format=yuv420p,geq=lum='{expr}':cb='{expr}':cr='{expr}'"


# ── Stylize ──────────────────────────────────────────────────────────────────


def _noir(v: Values, _w: int, _h: int) -> str:
    return f"hue=s=0,eq=contrast={_n(v['contrast']):.2f}:brightness={_n(v['brightness']):.2f}"


def _sepia(v: Values, _w: int, _h: int) -> str:
    a = _n(v["amount"])
    m = (0.393, 0.769, 0.189, 0.349, 0.686, 0.168, 0.272, 0.534, 0.131)
    ident = (1, 0, 0, 0, 1, 0, 0, 0, 1)
    k = [i + (s - i) * a for s, i in zip(m, ident, strict=True)]
    return (
        f"colorchannelmixer=rr={k[0]:.3f}:rg={k[1]:.3f}:rb={k[2]:.3f}"
        f":gr={k[3]:.3f}:gg={k[4]:.3f}:gb={k[5]:.3f}"
        f":br={k[6]:.3f}:bg={k[7]:.3f}:bb={k[8]:.3f}"
    )


def _duotone(v: Values, _w: int, _h: int) -> str:
    (r1, g1, b1), (r2, g2, b2) = _hex(v["shadows"]), _hex(v["highlights"])

    def ch(a: int, b: int) -> str:
        return f"'{a}+({b - a})*val/255'"

    return f"hue=s=0,format=rgb24,lutrgb=r={ch(r1, r2)}:g={ch(g1, g2)}:b={ch(b1, b2)}"


def _film(v: Values, _w: int, _h: int) -> str:
    look = str(v["look"])
    if look == "bleach_bypass":  # silver kept in the print: muted, contrasty, metallic
        return "eq=saturation=0.45:contrast=1.35:gamma=0.95,curves=preset=increase_contrast"
    if look == "lomo":  # toy-camera: saturated, contrasty, dark corners
        return "eq=saturation=1.45:contrast=1.25,curves=preset=cross_process,vignette=angle=0.9"
    return f"curves=preset={look}"


def _teal_orange(v: Values, _w: int, _h: int) -> str:
    a = _n(v["amount"])
    return (
        f"colorbalance=rs={-0.25 * a:.3f}:gs={0.05 * a:.3f}:bs={0.25 * a:.3f}"
        f":rh={0.2 * a:.3f}:gh={0.05 * a:.3f}:bh={-0.2 * a:.3f},eq=saturation={1 + 0.2 * a:.2f}"
    )


def _thermal(v: Values, _w: int, _h: int) -> str:
    return f"format=yuv444p,pseudocolor=preset={v['palette']}"


def _negative(_v: Values, _w: int, _h: int) -> str:
    return "negate"


def _posterize(v: Values, _w: int, _h: int) -> str:
    step = max(1, round(256 / max(2, int(_n(v["levels"])))))
    q = f"'floor(val/{step})*{step}+{step // 2}'"
    return f"format=rgb24,lutrgb=r={q}:g={q}:b={q}"


def _cartoon(v: Values, _w: int, _h: int) -> str:
    step = max(1, round(256 / max(2, int(_n(v["levels"])))))
    q = f"'floor(val/{step})*{step}+{step // 2}'"
    edge = 0.05 + 0.25 * (1 - _n(v["lines"]))
    if v.get("style") == "ink":  # the picture as it is, with dark outlines drawn on
        return (
            "format=gbrp,split[cta][ctb];"
            f"[ctb]format=gray,edgedetect=low={edge / 2:.3f}:high={edge:.3f},negate,format=gbrp[cte];"
            "[cta][cte]blend=all_mode=multiply"
        )
    return (
        "format=gbrp,split[cta][ctb];"
        f"[cta]smartblur=lr=2:ls=0.6,format=rgb24,lutrgb=r={q}:g={q}:b={q},format=gbrp[ctp];"
        f"[ctb]format=gray,edgedetect=low={edge / 2:.3f}:high={edge:.3f},negate,format=gbrp[cte];"
        "[ctp][cte]blend=all_mode=multiply"
    )


def _sketch(v: Values, _w: int, _h: int) -> str:
    edge = 0.02 + 0.15 * (1 - _n(v["detail"]))
    base = f"format=gray,edgedetect=low={edge / 2:.3f}:high={edge:.3f},negate"
    if v["paper"] == "faded":
        return (
            f"format=gbrp,split[ska][skb];[ska]{base},format=gbrp[ske];"
            "[skb]eq=saturation=0.6:brightness=0.15[skc];[skc][ske]blend=all_mode=multiply"
        )
    return base


def _neon(v: Values, _w: int, _h: int) -> str:
    """The outlines alone glowing on black: in the picture's own colours
    turned up, or all in one colour."""
    g = _n(v["glow"])
    if v["tint"] == "one":
        r, gr, b = _hex(v["colour"])
        paint = (
            "[nea]null[nexa];[nee]format=rgb24,"
            f"lutrgb=r='val*{r}/255':g='val*{gr}/255':b='val*{b}/255',format=gbrp,"
            "curves=all='0/0 0.35/1 1/1'[nem];[nexa]nullsink;"
        )
        tail = "[nem]split[nef][neg];"
    else:
        paint = "[nea]eq=saturation=3:brightness=0.1,format=gbrp[nec];"
        tail = "[nec][nee]blend=all_mode=multiply,curves=all='0/0 0.35/1 1/1',split[nef][neg];"
    return (
        "format=gbrp,split[nea][neb];"
        "[neb]format=gray,edgedetect=low=0.03:high=0.09,format=gbrp[nee];"
        f"{paint}{tail}"
        f"[neg]gblur=sigma={2 + 10 * g:.1f}[neh];"
        f"[nef][neh]blend=all_mode=screen:all_opacity={0.6 + 0.4 * g:.2f}"
    )


def _emboss(v: Values, _w: int, _h: int) -> str:
    """Raised relief: grey, or laid over the picture's own colours."""
    s = _n(v["strength"])
    relief = f"format=gray,convolution=0m='-2 -1 0 -1 0 1 0 1 2':0rdiv={1 / s:.3f}:0bias=128"
    if v["colour"] == "grey":
        return relief
    return (
        f"format=gbrp,split[ema][emb];[emb]{relief},format=gbrp[emc];"
        "[ema][emc]blend=all_mode=overlay"
    )


def _glow(v: Values, _w: int, _h: int) -> str:
    return (
        f"format=gbrp,split[gla][glb];[glb]gblur=sigma={_n(v['size']):.1f}[glc];"
        f"[gla][glc]blend=all_mode=screen:all_opacity={_n(v['amount']):.2f}"
    )


def _dreamy(v: Values, _w: int, _h: int) -> str:
    return (
        f"format=gbrp,split[dra][drb];[drb]gblur=sigma={_n(v['softness']):.1f},"
        "eq=brightness=0.06:saturation=1.15,format=gbrp[drc];"
        f"[dra][drc]blend=all_mode=softlight:all_opacity={_n(v['amount']):.2f}"
    )


def _old_film(v: Values, _w: int, _h: int) -> str:
    a = _n(v["age"])
    flicker = 0.03 + 0.05 * a
    return (
        f"{_sepia({'amount': 0.4 + 0.6 * a}, _w, _h)},"
        f"noise=alls={int(8 + 25 * a)}:allf=t,"
        f"eq=brightness='{flicker:.3f}*sin(t*37)*sin(t*13)':eval=frame,"
        f"vignette=angle={0.35 + 0.4 * a:.2f}"
    )


def _crt(v: Values, _w: int, _h: int) -> str:
    dark = 1 - 0.6 * _n(v["lines"])
    return (
        "format=yuv420p,"
        f"geq=lum='p(X,Y)*if(mod(Y,2),{dark:.3f},1)':cb='p(X,Y)':cr='p(X,Y)',"
        f"lenscorrection=k1={0.08 * _n(v['curve']):.3f}:k2={0.04 * _n(v['curve']):.3f},"
        "rgbashift=rh=2:bh=-2,vignette=angle=0.5"
    )


def _pixelate(v: Values, _w: int, _h: int) -> str:
    b = int(_n(v["block"]))
    return f"pixelize=w={b}:h={b}"


def _rainbow(v: Values, _w: int, _h: int) -> str:
    return f"hue=h='t*{_n(v['speed']) * 120:.1f}':s={_n(v['saturation']):.2f}"


# ── Distort & time ───────────────────────────────────────────────────────────


def _cycle(v: Values) -> str:
    """ ", turning the colours round the rainbow" at the effect's colour-cycle speed."""
    c = _n(v.get("cycle", 0.0))
    return f",hue=h='t*{c * 120:.1f}'" if c > 0 else ""


def _kaleidoscope(v: Values, _w: int, _h: int) -> str:
    n = max(2, int(_n(v["segments"])))
    seg = 2 * math.pi / n
    spin = _n(v["spin"])
    zoom = _n(v["zoom"])
    pulse = _n(v["pulse"])
    cx, cy = _n(v["cx"]) / 100, _n(v["cy"]) / 100
    # polar coordinates around the centre; the angle folded into one wedge
    # (mirrored, or repeated as it is), then read back from the picture -
    # zoom < 1 reads nearer the centre, the pulse makes it breathe
    scale = f"{1 / zoom:.4f}*(1+{pulse * 0.25:.3f}*sin(T*2))"
    fold = (
        f"st(3,abs(ld(3)-{seg / 2:.6f}));"
        if v["style"] == "mirrored"
        else f"st(3,ld(3)-{seg / 2:.6f});"
    )
    expr = (
        f"st(0,X-W*{cx:.3f});st(1,Y-H*{cy:.3f});st(2,hypot(ld(0),ld(1))*{scale});"
        f"st(3,atan2(ld(1),ld(0))+{spin:.4f}*T);"
        f"st(3,ld(3)-{seg:.6f}*floor(ld(3)/{seg:.6f}));"
        f"{fold}"
        f"p(W*{cx:.3f}+ld(2)*cos(ld(3)),H*{cy:.3f}+ld(2)*sin(ld(3)))"
    )
    return _geq(expr) + _cycle(v)


def _mirror(v: Values, _w: int, _h: int) -> str:
    """One half (or the top-left quarter) reflected onto the rest."""
    side = str(v["side"])
    if side == "four":
        return (
            "crop=iw/2:ih/2:0:0,split[mra][mrb];[mrb]hflip[mrc];[mra][mrc]hstack,"
            "split[mrd][mre];[mre]vflip[mrf];[mrd][mrf]vstack"
        )
    crop, flip, stack, first = {
        "left": ("iw/2:ih:0:0", "hflip", "hstack", True),
        "right": ("iw/2:ih:iw/2:0", "hflip", "hstack", False),
        "top": ("iw:ih/2:0:0", "vflip", "vstack", True),
        "bottom": ("iw:ih/2:0:ih/2", "vflip", "vstack", False),
    }[side]
    pair = "[mra][mrc]" if first else "[mrc][mra]"
    return f"crop={crop},split[mra][mrb];[mrb]{flip}[mrc];{pair}{stack}"


def _swirl(v: Values, _w: int, _h: int) -> str:
    s = _n(v["twist"])
    r = _n(v["radius"])
    spin = _n(v["spin"])
    cx, cy = _n(v["cx"]) / 100, _n(v["cy"]) / 100
    expr = (
        f"st(0,X-W*{cx:.3f});st(1,Y-H*{cy:.3f});st(2,hypot(ld(0),ld(1)));"
        f"st(4,{r:.3f}*min(W,H)/2);"
        f"st(5,if(lt(ld(2),ld(4)),{s:.3f}*(1-ld(2)/ld(4))*(1+{spin:.3f}*sin(T)),0));"
        "st(3,atan2(ld(1),ld(0))+ld(5));"
        f"p(W*{cx:.3f}+ld(2)*cos(ld(3)),H*{cy:.3f}+ld(2)*sin(ld(3)))"
    )
    return _geq(expr)


def _ripple(v: Values, _w: int, _h: int) -> str:
    amp = _n(v["height"])  # % of the picture
    waves = _n(v["waves"])
    speed = _n(v["speed"])
    cx, cy = _n(v["cx"]) / 100, _n(v["cy"]) / 100
    if v["direction"] == "circles":
        expr = (
            f"st(0,X-W*{cx:.3f});st(1,Y-H*{cy:.3f});st(2,hypot(ld(0),ld(1))+1);"
            f"st(5,{amp / 100:.4f}*min(W,H)*sin(ld(2)/min(W,H)*{waves * 2 * math.pi:.4f}"
            f"-T*{speed * 2 * math.pi:.4f}));"
            "p(X+ld(0)/ld(2)*ld(5),Y+ld(1)/ld(2)*ld(5))"
        )
    else:
        k, sp = waves * 2 * math.pi, speed * 2 * math.pi
        expr = f"p(X+{amp / 100:.4f}*W*sin(Y/H*{k:.4f}+T*{sp:.4f}),Y)"
    return _geq(expr)


def _fisheye(v: Values, _w: int, _h: int) -> str:
    k = _n(v["bulge"])
    # lenscorrection: positive k1 pinches the middle (barrel), negative bulges it
    return f"lenscorrection=k1={-0.6 * k:.3f}:k2={-0.25 * k:.3f}"


def _tiles(v: Values, _w: int, _h: int) -> str:
    n = max(2, min(6, int(_n(v["tiles"]))))
    if v["style"] == "mirrored":  # every other tile flipped: seamless edges
        return _kaleido_tiles(
            {"tiles": n, "piece": 100, "x": 0, "y": 0, "drift": 0, "speed": 1, "style": "mirrored"},
            _w,
            _h,
        )
    labels = "".join(f"[t{i}]" for i in range(n))
    rows = "".join(f"[r{i}]" for i in range(n))
    return (
        f"scale=iw/{n}:ih/{n},split={n}{labels};{labels}hstack=inputs={n},"
        f"split={n}{rows};{rows}vstack=inputs={n}"
    )


def _kaleido_tiles(v: Values, w: int, h: int) -> str:
    """A part of the picture repeated in a grid, every other tile mirrored -
    a kaleidoscope pattern made of that part (drifting across it if asked)."""
    n = max(2, min(8, int(_n(v["tiles"]))))
    size = _n(v["piece"]) / 100
    px_, py_ = _n(v["x"]) / 100, _n(v["y"]) / 100
    drift = _n(v["drift"])
    speed = _n(v.get("speed", 1.0))
    cw, ch = max(16, int(w * size) // 2 * 2), max(16, int(h * size) // 2 * 2)
    room_x, room_y = w - cw, h - ch
    # where the piece is taken from, wandering gently around the chosen spot
    x = f"{room_x * px_:.1f}+{room_x * drift / 2:.1f}*sin(t*{0.7 * speed:.3f})"
    y = f"{room_y * py_:.1f}+{room_y * drift / 2:.1f}*cos(t*{0.5 * speed:.3f})"
    tw, th = max(2, w // n // 2 * 2), max(2, h // n // 2 * 2)
    style = str(v.get("style", "mirrored"))
    hflip = {"mirrored": "hflip", "plain": "null", "turned": "hflip,vflip"}[style]
    vflip = {"mirrored": "vflip", "plain": "null", "turned": "hflip,vflip"}[style]
    plain, flipped = (n + 1) // 2, n // 2
    a = "".join(f"[kta{i}]" for i in range(plain))
    b = "".join(f"[ktb{i}]" for i in range(flipped))
    row = "".join(f"[kta{i}]" + (f"[ktb{i}]" if i < flipped else "") for i in range(plain))
    ra = "".join(f"[kra{i}]" for i in range(plain))
    rb = "".join(f"[krb{i}]" for i in range(flipped))
    rows = "".join(f"[kra{i}]" + (f"[krb{i}]" if i < flipped else "") for i in range(plain))
    return (
        f"crop={cw}:{ch}:x='min(max({x},0),{room_x})':y='min(max({y},0),{room_y})',"
        f"scale={tw}:{th},split[ktp][ktq];[ktq]{hflip}[ktf];"
        f"[ktp]split={plain}{a};[ktf]split={flipped}{b};"
        f"{row}hstack=inputs={n},split[krp][krq];[krq]{vflip}[krf];"
        f"[krp]split={plain}{ra};[krf]split={flipped}{rb};"
        f"{rows}vstack=inputs={n}" + _cycle(v)
    )


def _shuffle_tiles(v: Values, w: int, h: int) -> str:
    """The picture cut into a grid and the pieces put back in a muddled order
    (the same order for the same number), some of them turned round."""
    import random

    n = max(2, min(6, int(_n(v["tiles"]))))
    rng = random.Random(int(_n(v["shuffle"])))
    order = list(range(n * n))
    while order == sorted(order):
        rng.shuffle(order)
    tw, th = max(2, w // n // 2 * 2), max(2, h // n // 2 * 2)
    turn = _n(v["turned"])
    labels = "".join(f"[st{i}]" for i in range(n * n))
    pieces: list[str] = []
    for slot, piece in enumerate(order):
        col, row = piece % n, piece // n
        flip = ",hflip,vflip" if rng.random() < turn else ""
        pieces.append(f"[st{slot}]crop={tw}:{th}:{col * tw}:{row * th}{flip}[sp{slot}]")
    layout = "|".join(f"{(i % n) * tw}_{(i // n) * th}" for i in range(n * n))
    inputs = "".join(f"[sp{i}]" for i in range(n * n))
    return (
        f"scale={tw * n}:{th * n},split={n * n}{labels};"
        + ";".join(pieces)
        + f";{inputs}xstack=inputs={n * n}:layout={layout}"
    )


def _trails(v: Values, _w: int, _h: int) -> str:
    return f"lagfun=decay={_n(v['length']):.3f}"


def _ghost(v: Values, _w: int, _h: int) -> str:
    n = max(2, int(_n(v["frames"])))
    return f"tmix=frames={n}"


def _strobe(v: Values, _w: int, _h: int) -> str:
    per = 1 / max(0.5, _n(v["rate"]))
    on = per * _n(v.get("flash_length", 0.5))
    r, g, b = _hex(v["flash"])
    return (
        f"drawbox=x=0:y=0:w=iw:h=ih:t=fill:c=0x{r:02x}{g:02x}{b:02x}@{_n(v['strength']):.2f}"
        f":enable='lt(mod(t,{per:.4f}),{on:.4f})'"
    )


def _step_print(v: Values, _w: int, _h: int) -> str:
    return f"fps={_n(v['fps']):g}"


# ── More looks ───────────────────────────────────────────────────────────────


#: a repeatable random number in [0, 1) from two values, for geq formulas
def _hash(a: str, b: str) -> str:
    return f"(sin(({a})*12.9898+({b})*78.233)*43758.5453-floor(sin(({a})*12.9898+({b})*78.233)*43758.5453))"


_TEXT_FILES: dict[str, str] = {}


def _text_file(text: str) -> str:
    """One drawtext text file per distinct text (previews rebuild chains often)."""
    if text not in _TEXT_FILES:
        from core.filters import drawtext_text_file

        _TEXT_FILES[text] = drawtext_text_file(text)
    return _TEXT_FILES[text]


def _colour_splash(v: Values, _w: int, _h: int) -> str:
    r, g, b = _hex(v["colour"])
    return (
        f"colorhold=color=0x{r:02x}{g:02x}{b:02x}:similarity={_n(v['range']):.3f}"
        f":blend={_n(v['softness']):.3f}"
    )


def _infrared(v: Values, _w: int, _h: int) -> str:
    if v["style"] == "white":  # black-and-white infrared: leaves glow white
        return (
            "colorchannelmixer=rr=0.1:rg=1.2:rb=-0.3:gr=0.1:gg=1.2:gb=-0.3:br=0.1:bg=1.2:bb=-0.3,"
            "format=gbrp,split[ira][irb];[irb]gblur=sigma=6[irc];"
            "[ira][irc]blend=all_mode=screen:all_opacity=0.35"
        )
    # false-colour infrared film: greens turn red and pink, skies deepen
    return "colorchannelmixer=rr=0.1:rg=0.9:gr=0.9:gg=0.1:bb=1.0,eq=saturation=1.3"


def _solarize(v: Values, _w: int, _h: int) -> str:
    th = int(_n(v["threshold"]))
    q = f"'if(gt(val,{th}),255-val,val)'"
    mono = "hue=s=0," if v["colour"] == "grey" else ""
    return f"{mono}format=rgb24,lutrgb=r={q}:g={q}:b={q},eq=contrast=1.4"


def _night_vision(v: Values, _w: int, _h: int) -> str:
    gain = _n(v["gain"])
    out = (
        f"hue=s=0,eq=brightness={0.05 + 0.15 * gain:.2f}:contrast={1.2 + 0.6 * gain:.2f},"
        "colorchannelmixer=rr=0.15:gg=1:bb=0.15,"
        f"noise=alls={int(10 + 30 * _n(v['noise']))}:allf=t,vignette=angle=0.75"
    )
    if v["view"] == "binoculars":
        inside = "lt(min(hypot(X-W*0.33,Y-H*0.5),hypot(X-W*0.67,Y-H*0.5)),H*0.44)"
        out += (
            f",format=yuv420p,geq=lum='if({inside},p(X,Y),16)'"
            f":cb='if({inside},p(X,Y),128)':cr='if({inside},p(X,Y),128)'"
        )
    return out


def _security_cam(v: Values, w: int, h: int) -> str:
    from core.filters import DrawText

    colour = "" if v["colour"] == "colour" else "hue=s=0,"
    out = (
        f"{colour}scale={max(160, w // 3 // 2 * 2)}:-2:flags=bilinear,"
        "eq=contrast=1.15:brightness=0.03,noise=alls=14:allf=t,"
        "fps=12,lenscorrection=k1=-0.12:k2=-0.03,vignette=angle=0.5,"
        f"scale={w}:{h}"
    )
    if v["stamp"] == "show":
        size = max(14, h // 22)
        text = DrawText(
            textfile=_text_file(f"CAM {int(_n(v['camera'])):02d}   %{{pts:hms}}"),
            font="mono",
            fontsize=size,
            fontcolor="white",
            x=str(size),
            y=str(size),
            shadowx=2,
            shadowy=2,
            expansion="normal",
        ).filter()
        out += f",{text}"
    return out


def _hologram(v: Values, _w: int, _h: int) -> str:
    r, g, b = _hex(v["colour"])
    flicker = _n(v["flicker"])
    lines = 1 - 0.6 * _n(v["lines"])
    return (
        "hue=s=0,format=rgb24,"
        f"lutrgb=r='val*{r}/255':g='val*{g}/255':b='val*{b}/255',format=gbrp,"
        f"geq=r='p(X,Y)*if(mod(Y,3),1,{lines:.3f})':g='p(X,Y)*if(mod(Y,3),1,{lines:.3f})'"
        f":b='p(X,Y)*if(mod(Y,3),1,{lines:.3f})',"
        "split[hoa][hob];[hob]gblur=sigma=8[hoc];[hoa][hoc]blend=all_mode=screen:all_opacity=0.6,"
        f"format=yuv420p,eq=brightness='{0.08 * flicker:.3f}*sin(t*31)*sin(t*7)':eval=frame,"
        "rgbashift=rh=3:bh=-3"
    )


def _underwater(v: Values, _w: int, _h: int) -> str:
    d = _n(v["depth"])
    wav = _n(v["waves"]) / 100
    light = _n(v["light"])
    sway = f"p(X+{wav:.4f}*W*sin(Y/H*9+T*1.7),Y+{wav / 2:.4f}*H*sin(X/W*7+T*1.3))"
    caustic = f"(1+{0.15 * light:.3f}*sin(X/W*23+T*2.1)*sin(Y/H*17-T*1.6))"
    return (
        f"colorchannelmixer=rr={1 - 0.6 * d:.2f}:gg={1 - 0.1 * d:.2f}:gb={0.15 * d:.2f}"
        f":bb={1 + 0.1 * d:.2f}:bg={0.2 * d:.2f},"
        f"format=yuv420p,geq=lum='min(255,{sway}*{caustic})':cb='{sway}':cr='{sway}',"
        "gblur=sigma=1.2"
    )


def _halftone(v: Values, _w: int, _h: int) -> str:
    n = int(_n(v["columns"]))
    # one dot per cell, bigger where the picture is darker; luma read in luma units
    cell = f"st(0,W/{n});st(1,(floor(X/ld(0))+0.5)*ld(0));st(2,(floor(Y/ld(0))+0.5)*ld(0));"
    dark = "st(3,lum(ld(1)/SW,ld(2)/SH));st(4,ld(0)*0.72*sqrt(1-ld(3)/255));"
    inside = "lt(hypot(X-ld(1),Y-ld(2)),ld(4))"
    if v["ink"] == "black":
        return f"format=yuv420p,geq=lum='{cell}{dark}if({inside},20,245)':cb='128':cr='128'"
    return (
        f"format=yuv420p,geq=lum='{cell}{dark}if({inside},ld(3)*0.85,245)'"
        f":cb='{cell}{dark}if({inside},p(ld(1),ld(2)),128)'"
        f":cr='{cell}{dark}if({inside},p(ld(1),ld(2)),128)'"
    )


def _led(v: Values, _w: int, _h: int) -> str:
    n = int(_n(v["columns"]))
    gap = _n(v["gap"])
    cell = f"st(0,W/{n});st(1,(floor(X/ld(0))+0.5)*ld(0));st(2,(floor(Y/ld(0))+0.5)*ld(0));"
    lit = f"lt(hypot(X-ld(1),Y-ld(2)),ld(0)*{0.5 - 0.4 * gap:.3f})"
    return (
        f"format=yuv420p,geq=lum='{cell}if({lit},min(255,p(ld(1),ld(2))*1.15),8)'"
        f":cb='{cell}if({lit},p(ld(1),ld(2)),128)':cr='{cell}if({lit},p(ld(1),ld(2)),128)'"
    )


def _watercolour(v: Values, _w: int, _h: int) -> str:
    wash = int(2 + 6 * _n(v["wash"]))
    edges = _n(v["edges"])
    return (
        "format=gbrp,split[wca][wcb];"
        f"[wca]median=radius={wash},eq=saturation=1.25:brightness=0.04,format=gbrp[wcc];"
        "[wcb]format=gray,edgedetect=low=0.04:high=0.12,negate,format=gbrp[wce];"
        f"[wcc][wce]blend=all_mode=multiply:all_opacity={edges:.2f},"
        "noise=alls=6:allf=0"
    )


_POP = {
    "warhol": (
        ("#ff2d95", "#fff200"),
        ("#00b7ff", "#ff7b00"),
        ("#7cff00", "#c400ff"),
        ("#ff0000", "#00ffd5"),
    ),
    "neon": (
        ("#000000", "#39ff14"),
        ("#000000", "#ff00ff"),
        ("#000000", "#00e5ff"),
        ("#000000", "#fff200"),
    ),
    "pastel": (
        ("#ffb3c6", "#fff1a8"),
        ("#a8e6ff", "#ffd6a5"),
        ("#caffbf", "#e2c2ff"),
        ("#ffc6ff", "#bdfffd"),
    ),
}


def _pop_art(v: Values, w: int, h: int) -> str:
    tw, th = max(2, w // 2 // 2 * 2), max(2, h // 2 // 2 * 2)
    pal = _POP.get(str(v["palette"]), _POP["warhol"])
    tiles: list[str] = []
    for i, (lo, hi) in enumerate(pal):
        (r1, g1, b1), (r2, g2, b2) = _hex(lo), _hex(hi)

        def ch(a: int, b: int) -> str:
            return f"'if(lt(val,90),{a // 3},if(lt(val,170),{a},{b}))'"

        tiles.append(
            f"[pp{i}]hue=s=0,format=rgb24,lutrgb=r={ch(r1, r2)}:g={ch(g1, g2)}:b={ch(b1, b2)}[pq{i}]"
        )
    return (
        f"scale={tw}:{th},split=4[pp0][pp1][pp2][pp3];"
        + ";".join(tiles)
        + f";[pq0][pq1][pq2][pq3]xstack=inputs=4:layout=0_0|{tw}_0|0_{th}|{tw}_{th}"
    )


def _spotlight(v: Values, _w: int, _h: int) -> str:
    size = _n(v["size"])
    dark = 1 - _n(v["darkness"])
    soft = max(0.01, _n(v["softness"]))
    cx, cy = _n(v["cx"]) / 100, _n(v["cy"]) / 100
    if v["motion"] == "wander":
        x = f"W*({cx:.3f}+0.2*sin(T*0.6))"
        y = f"H*({cy:.3f}+0.15*sin(T*0.9))"
    else:
        x, y = f"W*{cx:.3f}", f"H*{cy:.3f}"
    k = (
        f"st(0,hypot((X-{x})/W*16/9,(Y-{y})/H)/{size:.3f});"
        f"st(1,{dark:.3f}+(1-{dark:.3f})*min(1,max(0,(1-ld(0))/{soft:.3f})));"
    )
    return (
        f"format=yuv420p,geq=lum='{k}p(X,Y)*ld(1)'"
        f":cb='{k}128+(p(X,Y)-128)*ld(1)':cr='{k}128+(p(X,Y)-128)*ld(1)'"
    )


def _miniature(v: Values, _w: int, _h: int) -> str:
    pos = _n(v["focus"]) / 100
    band = max(0.02, _n(v["band"]) / 100)
    blur = _n(v["blur"])
    g = f"255*min(1,max(0,(abs(Y/H-{pos:.3f})-{band / 2:.3f})/{band / 2:.3f}))"
    return (
        "format=yuv420p,split=3[mia][mib][mic];"
        f"[mib]gblur=sigma={blur:.1f}[mid];"
        f"[mic]geq=lum='{g}':cb='{g}':cr='{g}'[mim];"
        f"[mia][mid][mim]maskedmerge,eq=saturation={1 + 0.5 * _n(v['colour']):.2f}:contrast=1.08"
    )


# ── More distortions, time and weather ───────────────────────────────────────


def _glitch(v: Values, _w: int, _h: int) -> str:
    amount = _n(v["amount"])
    size = _n(v["shift"])
    rate = _n(v["glitches"])
    band = "floor(Y/H*24)"
    tick = f"floor(T*{rate:.2f})"
    r1, r2 = _hash(band, tick), _hash(f"{band}+7", f"{tick}+3")

    def shifted(extra: float) -> str:
        return f"p(X+if(gt({r1},{1 - amount:.3f}),({r2}-0.5)*W*{size:.3f}*{1 + extra},0),Y)"

    return f"format=yuv420p,geq=lum='{shifted(0)}':cb='{shifted(0.6)}':cr='{shifted(-0.6)}'"


def _static(v: Values, _w: int, _h: int) -> str:
    base = _n(v["hiss"])
    chance = _n(v["bursts"])
    burst = f"if(lt({_hash('floor(T*8)', '1')},{chance:.3f}),0.85,{base:.3f})"
    return (
        "format=yuv420p,split[sta][stb];[stb]noise=alls=100:allf=t+u,hue=s=0[stc];"
        f"[sta][stc]blend=all_expr='A*(1-{burst})+B*{burst}'"
    )


def _rain(v: Values, _w: int, _h: int) -> str:
    density = 0.02 + 0.1 * _n(v["amount"])
    speed = 0.5 + 2.5 * _n(v["speed"])
    drop = f"{_hash('X', f'floor((Y/H-T*{speed:.3f})*18)')}"
    return (
        "format=yuv420p,split[rna][rnb];"
        f"[rnb]format=gray,geq=lum='if(lt({drop},{density:.3f}),255,0)',"
        f"avgblur=sizeX=1:sizeY=6,shear=shx={_n(v['slant']) * -0.3:.3f},format=gbrp[rnc];"
        f"[rna]eq=brightness={-0.12 * _n(v['gloom']):.3f}:saturation={1 - 0.4 * _n(v['gloom']):.2f},"
        "format=gbrp[rnd];[rnd][rnc]blend=all_mode=screen:all_opacity=0.55"
    )


def _snow(v: Values, _w: int, _h: int) -> str:
    density = 0.05 + 0.4 * _n(v["amount"])
    speed = 0.05 + 0.3 * _n(v["speed"])
    cell = f"H/{int(40 - 25 * _n(v['size']))}"
    flake = (
        f"st(0,{cell});st(5,Y-T*{speed:.3f}*H);"
        f"st(6,X+sin(T*1.3+floor(ld(5)/ld(0)))*ld(0)*0.3);"
        "st(1,floor(ld(6)/ld(0)));st(2,floor(ld(5)/ld(0)));"
        f"st(3,{_hash('ld(1)', 'ld(2)')});st(4,{_hash('ld(2)+5', 'ld(1)+9')});"
        f"if(lt(ld(3),{density:.3f})*lt(hypot(ld(6)-(ld(1)+0.2+0.6*ld(4))*ld(0),"
        f"ld(5)-(ld(2)+0.2+0.6*ld(3))*ld(0)),ld(0)*(0.08+0.12*ld(4))),255,0)"
    )
    return (
        "format=yuv420p,split[sna][snb];"
        f"[snb]format=gray,geq=lum='{flake}',gblur=sigma=1,format=gbrp[snc];"
        "[sna]format=gbrp[snd];[snd][snc]blend=all_mode=screen"
    )


def _frosted(v: Values, _w: int, _h: int) -> str:
    k = _n(v["roughness"]) / 100
    t = "+floor(T*12)" if v["motion"] == "shimmer" else ""
    a = _hash(f"X/SW{t}", "Y/SH")
    b = _hash(f"Y/SH+3{t}", "X/SW+5")
    expr = f"p(X+({a}-0.5)*W*{k:.4f},Y+({b}-0.5)*W*{k:.4f})"
    return _geq(expr)


def _pixel_smear(v: Values, _w: int, _h: int) -> str:
    pos = _n(v["position"]) / 100
    speed = _n(v["sweep"])
    at = f"({pos:.3f}+{speed:.3f}*T-floor({pos:.3f}+{speed:.3f}*T))" if speed > 0 else f"{pos:.3f}"
    side = str(v["towards"])
    expr = {
        "to_right": f"p(min(X,W*{at}),Y)",
        "to_left": f"p(max(X,W*{at}),Y)",
        "to_bottom": f"p(X,min(Y,H*{at}))",
        "to_top": f"p(X,max(Y,H*{at}))",
    }[side]
    return _geq(expr)


def _spin(v: Values, w: int, h: int) -> str:
    speed = _n(v["speed"])
    if v["style"] == "rock":
        angle = f"{math.radians(_n(v['angle'])):.4f}*sin(t*{speed * 2 * math.pi:.4f})"
    else:
        angle = f"t*{speed * 2 * math.pi:.4f}"
    if v["fill"] == "zoom":  # zoomed in far enough that the corners never show
        z = math.hypot(w, h) / min(w, h)
        zw, zh = int(w * z) // 2 * 2, int(h * z) // 2 * 2
        return f"scale={zw}:{zh},rotate=a='{angle}':ow={zw}:oh={zh},crop={w}:{h}"
    return f"rotate=a='{angle}':fillcolor=black"


def _zoom_blur(v: Values, w: int, h: int) -> str:
    n = 5
    k = _n(v["strength"]) * 0.06
    parts = [
        f"[zb{i}]scale={int(w * (1 + k * i)) // 2 * 2}:-2,crop={w}:{h}[zc{i}]" for i in range(n)
    ]
    ins = "".join(f"[zb{i}]" for i in range(n))
    outs = "".join(f"[zc{i}]" for i in range(n))
    return f"split={n}{ins};" + ";".join(parts) + f";{outs}mix=inputs={n}"


def _droste(v: Values, w: int, h: int) -> str:
    """The picture inside itself, again and again, smaller each time."""
    levels = int(_n(v["nesting"]))
    s = _n(v["scale"])
    twist = _n(v["twist"])
    labels = "".join(f"[dr{i}]" for i in range(levels + 1))
    out = [f"split={levels + 1}{labels}"]
    prev = "[dr0]"
    for i in range(1, levels + 1):
        sw, sh = max(2, int(w * s**i) // 2 * 2), max(2, int(h * s**i) // 2 * 2)
        turn = (
            f",rotate=a={math.radians(twist * i):.4f}:fillcolor=none,format=yuva420p"
            if twist
            else ""
        )
        out.append(f"[dr{i}]scale={sw}:{sh}{turn}[ds{i}]")
        out.append(f"{prev}[ds{i}]overlay=(W-w)/2:(H-h)/2[do{i}]")
        prev = f"[do{i}]"
    # the last overlay's output is the chain's output: drop its label
    last = out[-1].rsplit("[", 1)[0]
    return ";".join([*out[:-1], last])


def _time_echo(v: Values, _w: int, _h: int) -> str:
    copies = int(_n(v["copies"]))
    delay = _n(v["delay"])
    fade = _n(v["fade"])
    labels = "".join(f"[te{i}]" for i in range(copies + 1))
    out = [f"split={copies + 1}{labels}"]
    prev = "[te0]"
    for i in range(1, copies + 1):
        alpha = fade**i
        out.append(
            f"[te{i}]setpts=PTS+{delay * i:.3f}/TB,format=yuva420p,"
            f"colorchannelmixer=aa={alpha:.3f}[tf{i}]"
        )
        out.append(f"{prev}[tf{i}]overlay=eof_action=pass[tg{i}]")
        prev = f"[tg{i}]"
    last = out[-1].rsplit("[", 1)[0]
    return ";".join([*out[:-1], last])


def _motion_xray(v: Values, _w: int, _h: int) -> str:
    gain = 2 + 10 * _n(v["sensitivity"])
    r, g, b = _hex(v["colour"])
    diff = (
        f"tblend=all_mode=difference,format=rgb24,"
        f"lutrgb=r='min(255,val*{gain:.1f}*{r}/255)':g='min(255,val*{gain:.1f}*{g}/255)'"
        f":b='min(255,val*{gain:.1f}*{b}/255)',format=gbrp"
    )
    if v["show"] == "moving":
        return f"format=gbrp,{diff}"
    return (
        f"format=gbrp,split[mxa][mxb];[mxb]{diff}[mxd];"
        "[mxa]lutrgb=r='val*0.45':g='val*0.45':b='val*0.45',format=gbrp[mxe];"
        "[mxe][mxd]blend=all_mode=screen"
    )


# ── 1.4.5: ten more ──────────────────────────────────────────────────────────


def _vhs(v: Values, w: int, h: int) -> str:
    """A worn video tape: soft picture, colour bleeding sideways, grain, a
    tracking band rolling down now and then, and PLAY in the corner."""
    from core.filters import DrawText

    wear = _n(v["wear"])
    track = _n(v["tracking"])
    out = (
        f"gblur=sigma={0.6 + 1.2 * wear:.2f}:sigmaV=0.3,"
        f"chromashift=cbh={int(2 + 6 * wear)}:crh={-int(2 + 6 * wear)},"
        f"eq=saturation={1.25 - 0.35 * wear:.2f}:contrast=1.06:brightness=0.02,"
        f"noise=alls={int(6 + 18 * wear)}:allf=t"
    )
    if track > 0:
        band = "st(0,Y/H-mod(T*0.13,1.4)+0.2);lt(abs(ld(0)),0.035)"
        shove = f"if({band},{track * 0.04:.4f}*W*sin(Y*0.9+T*40),0)"
        out += f",{_geq(f'p(X+{shove},Y)')}"
    if v["stamp"] == "show":
        size = max(14, h // 18)
        text = DrawText(
            textfile=_text_file("PLAY  %{pts:hms}"),
            font="mono",
            fontsize=size,
            fontcolor="white",
            x=str(size),
            y=str(size),
            shadowx=2,
            shadowy=2,
            expansion="normal",
        ).filter()
        out += f",{text}"
    return out


#: retro screens' palettes, darkest to lightest
_RETRO = {
    "gameboy": ("#0f380f", "#306230", "#8bac0f", "#9bbc0f"),
    "cga": ("#000000", "#ff55ff", "#55ffff", "#ffffff"),
    "amber": ("#140800", "#5c3200", "#b36b00", "#ffb000"),
    "virtualboy": ("#000000", "#550000", "#aa0000", "#ff0000"),
}


def _retro(v: Values, w: int, h: int) -> str:
    """Chunky pixels in the four colours of an old handheld or computer screen."""
    b = max(1, int(_n(v["block"])))
    pal = [_hex(c) for c in _RETRO.get(str(v["palette"]), _RETRO["gameboy"])]

    def ch(i: int) -> str:
        c = [p[i] for p in pal]
        return f"'if(lt(val,64),{c[0]},if(lt(val,128),{c[1]},if(lt(val,192),{c[2]},{c[3]})))'"

    sw, sh = max(2, w // b // 2 * 2), max(2, h // b // 2 * 2)
    return (
        f"scale={sw}:{sh}:flags=area,hue=s=0,eq=contrast=1.15,format=rgb24,"
        f"lutrgb=r={ch(0)}:g={ch(1)}:b={ch(2)},scale={w}:{h}:flags=neighbor"
    )


_CINEMA_RATIOS = {"r239": 2.39, "r200": 2.0, "r185": 1.85}


def _cinema(v: Values, w: int, h: int) -> str:
    """Black bars top and bottom for a wide film shape, with a film grade."""
    grade = str(v["grade"])
    look = {
        "teal_orange": _teal_orange({"amount": 0.6}, w, h),
        "warm": "colorbalance=rm=0.08:gm=0.02:bm=-0.08:rh=0.06:bh=-0.06,eq=saturation=1.1",
        "cold": "colorbalance=rm=-0.06:bm=0.08:rs=-0.04:bs=0.06,eq=saturation=0.9",
        "natural": "eq=contrast=1.05",
    }.get(grade, "eq=contrast=1.05")
    vig = _n(v["vignette"])
    out = look + (f",vignette=angle={0.2 + 0.5 * vig:.2f}" if vig > 0 else "")
    ratio = _CINEMA_RATIOS.get(str(v["ratio"]), 2.39)
    bar = max(0, round((h - w / ratio) / 2))
    if bar > 0:
        out += (
            f",drawbox=x=0:y=0:w=iw:h={bar}:t=fill:c=black"
            f",drawbox=x=0:y=ih-{bar}:w=iw:h={bar}:t=fill:c=black"
        )
    return out


def _light_leak(v: Values, _w: int, _h: int) -> str:
    """Warm light spilling in from the edges and drifting, like film that let light in."""
    a = _n(v["amount"])
    sp = _n(v["speed"])
    r, g, b = _hex(v["colour"])
    blob = (
        f"st(0,max(0,1-hypot(X/W-(0.05+0.25*sin(T*{0.35 * sp:.3f})),"
        f"(Y/H-0.35-0.2*sin(T*{0.23 * sp:.3f}))*1.3)/0.55));"
        f"st(1,max(0,1-hypot(X/W-(0.95-0.2*sin(T*{0.29 * sp:.3f}+1)),"
        f"(Y/H-0.7)*1.4)/0.45));"
        f"st(2,min(1,(ld(0)*ld(0)+0.8*ld(1)*ld(1))*{a:.3f}*(0.85+0.15*sin(T*{1.3 * sp:.3f}))));"
    )

    def screen(fn: str, c: int) -> str:
        return f"'{blob}255-(255-{fn}(X,Y))*(255-{c}*ld(2))/255'"

    return f"format=gbrp,geq=r={screen('r', r)}:g={screen('g', g)}:b={screen('b', b)}"


def _chromatic(v: Values, _w: int, _h: int) -> str:
    """Red and blue pulled apart towards the edges, as a cheap lens does."""
    k = _n(v["strength"]) / 100
    pulse = _n(v["pulse"])
    amt = f"{k:.4f}*(1+{pulse:.3f}*sin(T*3))"

    def at(sign: str) -> str:
        return f"W/2+(X-W/2)*(1{sign}{amt}),H/2+(Y-H/2)*(1{sign}{amt})"

    return f"format=gbrp,geq=r='r({at('-')})':g='g(X,Y)':b='b({at('+')})'"


def _shake(v: Values, w: int, h: int) -> str:
    """The camera shaking: a gentle handheld sway or an earthquake's jolts."""
    a = _n(v["amount"])
    sp = _n(v["speed"])
    z = 1 + 0.12 * a
    zw, zh = int(w * z) // 2 * 2, int(h * z) // 2 * 2
    mx, my = (zw - w) / 2, (zh - h) / 2
    if v["style"] == "earthquake":
        dx = f"(random(1)*2-1)*if(lt(mod(t*{2 + 6 * sp:.2f},1),0.5),1,0.4)"
        dy = f"(random(2)*2-1)*if(lt(mod(t*{2 + 6 * sp:.2f},1),0.5),1,0.4)"
    else:
        f = 0.6 + 2.4 * sp
        dx = f"(0.6*sin(t*{f:.3f})+0.4*sin(t*{f * 2.3:.3f}+1))"
        dy = f"(0.6*sin(t*{f * 1.3:.3f}+2)+0.4*sin(t*{f * 2.9:.3f}))"
    return f"scale={zw}:{zh},crop={w}:{h}:x='{mx:.1f}+{mx:.1f}*{dx}':y='{my:.1f}+{my:.1f}*{dy}'"


def _zoom_pulse(v: Values, _w: int, _h: int) -> str:
    """The picture punching in on every beat, like a music video."""
    a = _n(v["amount"])
    per = 60 / max(30.0, _n(v["bpm"]))
    phase = f"mod(T,{per:.4f})/{per:.4f}"
    shape = f"exp(-{phase}*7)" if v["style"] == "kick" else f"(1-cos(2*PI*{phase}))/2"
    z = f"(1+{a:.3f}*{shape})"
    return _geq(f"p(W/2+(X-W/2)/{z},H/2+(Y-H/2)/{z})")


def _heat_haze(v: Values, _w: int, _h: int) -> str:
    """Air shimmering over hot ground."""
    k = _n(v["strength"]) / 100
    sp = 1 + 4 * _n(v["speed"])
    rise = "(Y/H)*(Y/H)*1.6" if v["area"] == "from_bottom" else "1"
    dx = f"{k:.4f}*W*{rise}*sin(Y/H*55+T*{sp * 4:.2f}+sin(X/W*17+T*{sp:.2f})*2)"
    dy = f"{k / 2:.4f}*H*{rise}*sin(X/W*41-T*{sp * 3:.2f})"
    return _geq(f"p(X+{dx},Y+{dy})")


def _delay_grid(v: Values, w: int, h: int) -> str:
    """The video in a grid, every tile a little behind the one before."""
    n = max(2, min(4, int(_n(v["tiles"]))))
    d = _n(v["delay"])
    tw, th = max(2, w // n // 2 * 2), max(2, h // n // 2 * 2)
    ins = "".join(f"[dg{i}]" for i in range(n * n))
    tiles = ";".join(
        f"[dg{i}]"
        + (f"tpad=start_duration={d * i:.3f}:start_mode=clone," if i else "")
        + f"scale={tw}:{th}[dh{i}]"
        for i in range(n * n)
    )
    layout = "|".join(f"{(i % n) * tw}_{(i // n) * th}" for i in range(n * n))
    outs = "".join(f"[dh{i}]" for i in range(n * n))
    return f"split={n * n}{ins};{tiles};{outs}xstack=inputs={n * n}:layout={layout}:shortest=1"


def _tiny_planet(v: Values, _w: int, _h: int) -> str:
    """The picture wrapped round into a little planet - or a tunnel."""
    zoom = _n(v["zoom"])
    spin = _n(v["spin"])
    across = "(ld(3)/(2*PI)+0.5)"
    if v["style"] == "tunnel":
        down = "clip(ld(2),0,1)"
    else:
        down = "clip(1-ld(2),0,1)"
    expr = (
        "st(0,X-W/2);st(1,Y-H/2);"
        f"st(2,hypot(ld(0),ld(1))/(min(W,H)/2)*{1 / zoom:.4f});"
        f"st(3,atan2(ld(1),ld(0))+{spin:.4f}*T);st(3,ld(3)-2*PI*floor(ld(3)/(2*PI)+0.5));"
        f"p(clip({across}*W,0,W-1),clip({down}*(H-1),0,H-1))"
    )
    return _geq(expr)


def _speed_lines(v: Values, _w: int, _h: int) -> str:
    """Comic-book speed lines: thin wedges rushing in from the edges towards a
    point, leaving its middle clear, a fresh random set many times a second."""
    cx, cy = _n(v["cx"]) / 100, _n(v["cy"]) / 100
    density = 0.1 + 0.5 * _n(v["amount"])
    clear = _n(v["clear"])
    tick = f"floor(T*{4 + 20 * _n(v['speed']):.2f})"
    rays = 150
    line = (
        f"st(0,X-W*{cx:.4f});st(1,Y-H*{cy:.4f});"
        f"st(2,(atan2(ld(1),ld(0))+PI)/(2*PI)*{rays});st(3,floor(ld(2)));"
        f"st(4,hypot(ld(0)/W,ld(1)/H)/0.7071);"
        f"st(5,{clear:.3f}*(0.7+0.6*{_hash('ld(3)+3', tick)}));"
        f"st(6,0.35*clip((ld(4)-ld(5))*2.5,0,1));"
        f"if(lt({_hash('ld(3)', tick)},{density:.3f})*gt(ld(4),ld(5))*lt(abs(ld(2)-ld(3)-0.5),ld(6)),"
        "255,0)"
    )
    r, g, b = _hex(v["colour"])
    return (
        "split[sla][slb];[slb]split[slc][sld];"
        f"[slc]format=rgb24,lutrgb=r={r}:g={g}:b={b},format=rgba[sle];"
        f"[sld]format=gray,geq=lum='{line}',gblur=sigma=0.6[slf];"
        "[sle][slf]alphamerge[slg];[sla][slg]overlay=format=auto"
    )


def _num(key: str, default: float, lo: float, hi: float, step: float = 0.01) -> Param:
    return Param(key, default, lo, hi, step)


def _pick(key: str, default: str, *choices: str) -> Param:
    return Param(key, default, kind="choice", choices=choices)


def _colour(key: str, default: str) -> Param:
    return Param(key, default, kind="colour")


EFFECTS: tuple[Effect, ...] = (
    # Stylize
    Effect(
        "noir",
        "stylize",
        (_num("contrast", 1.3, 0.5, 2.5), _num("brightness", 0.0, -0.3, 0.3)),
        _noir,
    ),
    Effect("sepia", "stylize", (_num("amount", 1.0, 0.1, 1.0),), _sepia),
    Effect(
        "duotone",
        "stylize",
        (_colour("shadows", "#1b1464"), _colour("highlights", "#ff9f43")),
        _duotone,
    ),
    Effect(
        "film",
        "stylize",
        (
            _pick(
                "look",
                "vintage",
                "vintage",
                "cross_process",
                "color_negative",
                "strong_contrast",
                "lighter",
                "darker",
                "bleach_bypass",
                "lomo",
            ),
        ),
        _film,
    ),
    Effect("teal_orange", "stylize", (_num("amount", 0.7, 0.1, 1.0),), _teal_orange),
    Effect(
        "thermal",
        "stylize",
        (_pick("palette", "turbo", "turbo", "heat", "magma", "viridis", "cool", "fiery"),),
        _thermal,
    ),
    Effect("negative", "stylize", (), _negative),
    Effect("posterize", "stylize", (_num("levels", 4, 2, 16, 1),), _posterize),
    Effect(
        "cartoon",
        "stylize",
        (
            _num("levels", 6, 3, 12, 1),
            _num("lines", 0.6, 0.0, 1.0),
            _pick("style", "flat", "flat", "ink"),
        ),
        _cartoon,
    ),
    Effect(
        "sketch",
        "stylize",
        (_num("detail", 0.6, 0.0, 1.0), _pick("paper", "white", "white", "faded")),
        _sketch,
    ),
    Effect(
        "neon",
        "stylize",
        (
            _num("glow", 0.5, 0.0, 1.0),
            _pick("tint", "own", "own", "one"),
            _colour("colour", "#39ff14"),
        ),
        _neon,
    ),
    Effect(
        "emboss",
        "stylize",
        (_num("strength", 1.0, 0.5, 3.0), _pick("colour", "grey", "grey", "keep")),
        _emboss,
    ),
    Effect("glow", "stylize", (_num("amount", 0.8, 0.1, 1.0), _num("size", 20, 2, 60, 1)), _glow),
    Effect(
        "dreamy",
        "stylize",
        (_num("amount", 0.7, 0.1, 1.0), _num("softness", 8, 2, 30, 1)),
        _dreamy,
    ),
    Effect("old_film", "stylize", (_num("age", 0.6, 0.0, 1.0),), _old_film),
    Effect("crt", "stylize", (_num("lines", 0.5, 0.0, 1.0), _num("curve", 0.5, 0.0, 1.0)), _crt),
    Effect("pixelate", "stylize", (_num("block", 16, 2, 96, 1),), _pixelate),
    Effect(
        "rainbow",
        "stylize",
        (_num("speed", 1.0, 0.1, 5.0), _num("saturation", 1.5, 0.5, 3.0)),
        _rainbow,
    ),
    # Distort & time
    Effect(
        "kaleidoscope",
        "distort",
        (
            _num("segments", 6, 3, 16, 1),
            _num("spin", 0.3, -2.0, 2.0),
            _num("zoom", 1.0, 0.5, 2.0),
            _pick("style", "mirrored", "mirrored", "repeated"),
            _num("pulse", 0.0, 0.0, 1.0),
            _num("cycle", 0.0, 0.0, 3.0),
            _num("cx", 50, 0, 100, 1),
            _num("cy", 50, 0, 100, 1),
        ),
        _kaleidoscope,
    ),
    Effect(
        "mirror",
        "distort",
        (_pick("side", "left", "left", "right", "top", "bottom", "four"),),
        _mirror,
    ),
    Effect(
        "swirl",
        "distort",
        (
            _num("twist", 3.0, -10.0, 10.0, 0.1),
            _num("radius", 0.8, 0.2, 1.5),
            _num("spin", 0.0, 0.0, 1.0),
            _num("cx", 50, 0, 100, 1),
            _num("cy", 50, 0, 100, 1),
        ),
        _swirl,
    ),
    Effect(
        "ripple",
        "distort",
        (
            _num("height", 1.5, 0.2, 6.0, 0.1),
            _num("waves", 4, 1, 20, 1),
            _num("speed", 0.5, 0.0, 3.0),
            _pick("direction", "circles", "circles", "sideways"),
            _num("cx", 50, 0, 100, 1),
            _num("cy", 50, 0, 100, 1),
        ),
        _ripple,
    ),
    Effect("fisheye", "distort", (_num("bulge", 0.5, -1.0, 1.0),), _fisheye),
    Effect(
        "tiles",
        "distort",
        (_num("tiles", 3, 2, 6, 1), _pick("style", "plain", "plain", "mirrored")),
        _tiles,
    ),
    Effect(
        "kaleido_tiles",
        "distort",
        (
            _num("tiles", 4, 2, 8, 1),
            _num("piece", 35, 10, 100, 1),
            _num("x", 50, 0, 100, 1),
            _num("y", 50, 0, 100, 1),
            _num("drift", 0.5, 0.0, 1.0),
            _num("speed", 1.0, 0.1, 5.0),
            _pick("style", "mirrored", "mirrored", "plain", "turned"),
            _num("cycle", 0.0, 0.0, 3.0),
        ),
        _kaleido_tiles,
    ),
    Effect(
        "shuffle_tiles",
        "distort",
        (_num("tiles", 3, 2, 6, 1), _num("shuffle", 1, 1, 50, 1), _num("turned", 0.0, 0.0, 1.0)),
        _shuffle_tiles,
    ),
    Effect("trails", "distort", (_num("length", 0.95, 0.80, 0.995, 0.005),), _trails),
    Effect("ghost", "distort", (_num("frames", 6, 2, 20, 1),), _ghost),
    Effect(
        "strobe",
        "distort",
        (
            _num("rate", 4, 1, 15, 0.5),
            _colour("flash", "#ffffff"),
            _num("strength", 0.6, 0.1, 1.0),
            _num("flash_length", 0.5, 0.1, 0.9),
        ),
        _strobe,
    ),
    Effect("step_print", "distort", (_num("fps", 8, 2, 15, 1),), _step_print),
    # 1.4.0, second wave: looks
    Effect(
        "colour_splash",
        "stylize",
        (
            _colour("colour", "#d01818"),
            _num("range", 0.3, 0.02, 0.8),
            _num("softness", 0.1, 0.0, 0.6),
        ),
        _colour_splash,
    ),
    Effect("infrared", "stylize", (_pick("style", "pink", "pink", "white"),), _infrared),
    Effect(
        "solarize",
        "stylize",
        (_num("threshold", 128, 40, 230, 1), _pick("colour", "keep", "keep", "grey")),
        _solarize,
    ),
    Effect(
        "night_vision",
        "stylize",
        (
            _num("gain", 0.6, 0.0, 1.0),
            _num("noise", 0.5, 0.0, 1.0),
            _pick("view", "plain", "plain", "binoculars"),
        ),
        _night_vision,
    ),
    Effect(
        "security_cam",
        "stylize",
        (
            _pick("colour", "grey", "grey", "colour"),
            _pick("stamp", "show", "show", "hide"),
            _num("camera", 1, 1, 99, 1),
        ),
        _security_cam,
    ),
    Effect(
        "hologram",
        "stylize",
        (
            _colour("colour", "#4de8ff"),
            _num("flicker", 0.5, 0.0, 1.0),
            _num("lines", 0.5, 0.0, 1.0),
        ),
        _hologram,
    ),
    Effect(
        "underwater",
        "stylize",
        (
            _num("depth", 0.6, 0.0, 1.0),
            _num("waves", 0.6, 0.0, 2.0),
            _num("light", 0.6, 0.0, 1.0),
        ),
        _underwater,
    ),
    Effect(
        "halftone",
        "stylize",
        (_num("columns", 80, 30, 200, 1), _pick("ink", "black", "black", "colour")),
        _halftone,
    ),
    Effect("led", "stylize", (_num("columns", 96, 32, 240, 1), _num("gap", 0.3, 0.0, 1.0)), _led),
    Effect(
        "watercolour",
        "stylize",
        (_num("wash", 0.7, 0.0, 1.0), _num("edges", 0.5, 0.0, 1.0)),
        _watercolour,
    ),
    Effect(
        "pop_art", "stylize", (_pick("palette", "warhol", "warhol", "neon", "pastel"),), _pop_art
    ),
    Effect(
        "spotlight",
        "stylize",
        (
            _num("size", 0.35, 0.1, 1.0),
            _num("darkness", 0.8, 0.2, 1.0),
            _num("softness", 0.4, 0.0, 1.0),
            _pick("motion", "still", "still", "wander"),
            _num("cx", 50, 0, 100, 1),
            _num("cy", 50, 0, 100, 1),
        ),
        _spotlight,
    ),
    Effect(
        "miniature",
        "stylize",
        (
            _num("focus", 55, 10, 90, 1),
            _num("band", 25, 5, 60, 1),
            _num("blur", 12, 2, 30, 1),
            _num("colour", 0.8, 0.0, 1.0),
        ),
        _miniature,
    ),
    # 1.4.0, second wave: distortions, time and weather
    Effect(
        "glitch",
        "distort",
        (
            _num("amount", 0.3, 0.05, 1.0),
            _num("shift", 0.15, 0.02, 0.5),
            _num("glitches", 8, 1, 30, 1),
        ),
        _glitch,
    ),
    Effect(
        "static", "distort", (_num("hiss", 0.1, 0.0, 0.6), _num("bursts", 0.15, 0.0, 1.0)), _static
    ),
    Effect(
        "rain",
        "distort",
        (
            _num("amount", 0.5, 0.0, 1.0),
            _num("speed", 0.5, 0.0, 1.0),
            _num("slant", 0.3, -1.0, 1.0),
            _num("gloom", 0.5, 0.0, 1.0),
        ),
        _rain,
    ),
    Effect(
        "snow",
        "distort",
        (_num("amount", 0.5, 0.0, 1.0), _num("speed", 0.4, 0.0, 1.0), _num("size", 0.5, 0.0, 1.0)),
        _snow,
    ),
    Effect(
        "frosted",
        "distort",
        (_num("roughness", 1.5, 0.2, 6.0, 0.1), _pick("motion", "still", "still", "shimmer")),
        _frosted,
    ),
    Effect(
        "pixel_smear",
        "distort",
        (
            _num("position", 50, 0, 100, 1),
            _pick("towards", "to_right", "to_right", "to_left", "to_bottom", "to_top"),
            _num("sweep", 0.0, 0.0, 1.0),
        ),
        _pixel_smear,
    ),
    Effect(
        "spin",
        "distort",
        (
            _num("speed", 0.25, -2.0, 2.0),
            _pick("style", "spin", "spin", "rock"),
            _num("angle", 15, 1, 90, 1),
            _pick("fill", "zoom", "zoom", "black"),
        ),
        _spin,
    ),
    Effect("zoom_blur", "distort", (_num("strength", 0.5, 0.1, 1.0),), _zoom_blur),
    Effect(
        "droste",
        "distort",
        (
            _num("nesting", 4, 2, 7, 1),
            _num("scale", 0.7, 0.4, 0.85),
            _num("twist", 0, -30, 30, 1),
        ),
        _droste,
    ),
    Effect(
        "time_echo",
        "distort",
        (
            _num("copies", 2, 1, 4, 1),
            _num("delay", 0.25, 0.05, 1.5),
            _num("fade", 0.5, 0.2, 0.9),
        ),
        _time_echo,
    ),
    Effect(
        "motion_xray",
        "distort",
        (
            _num("sensitivity", 0.5, 0.0, 1.0),
            _colour("colour", "#7df9ff"),
            _pick("show", "over", "over", "moving"),
        ),
        _motion_xray,
    ),
    # 1.4.5: ten more
    Effect(
        "vhs",
        "stylize",
        (
            _num("wear", 0.5, 0.0, 1.0),
            _num("tracking", 0.5, 0.0, 1.0),
            _pick("stamp", "show", "show", "hide"),
        ),
        _vhs,
    ),
    Effect(
        "retro",
        "stylize",
        (
            _pick("palette", "gameboy", "gameboy", "cga", "amber", "virtualboy"),
            _num("block", 4, 1, 16, 1),
        ),
        _retro,
    ),
    Effect(
        "cinema",
        "stylize",
        (
            _pick("ratio", "r239", "r239", "r200", "r185"),
            _pick("grade", "teal_orange", "teal_orange", "warm", "cold", "natural"),
            _num("vignette", 0.4, 0.0, 1.0),
        ),
        _cinema,
    ),
    Effect(
        "light_leak",
        "stylize",
        (
            _num("amount", 0.7, 0.1, 1.0),
            _num("speed", 1.0, 0.1, 4.0),
            _colour("colour", "#ff8a3d"),
        ),
        _light_leak,
    ),
    Effect(
        "chromatic",
        "distort",
        (_num("strength", 1.5, 0.2, 6.0, 0.1), _num("pulse", 0.0, 0.0, 1.0)),
        _chromatic,
    ),
    Effect(
        "shake",
        "distort",
        (
            _num("amount", 0.4, 0.05, 1.0),
            _num("speed", 0.5, 0.0, 1.0),
            _pick("style", "handheld", "handheld", "earthquake"),
        ),
        _shake,
    ),
    Effect(
        "zoom_pulse",
        "distort",
        (
            _num("amount", 0.12, 0.02, 0.4),
            _num("bpm", 120, 40, 200, 1),
            _pick("style", "kick", "kick", "smooth"),
        ),
        _zoom_pulse,
    ),
    Effect(
        "heat_haze",
        "distort",
        (
            _num("strength", 0.6, 0.1, 3.0, 0.1),
            _num("speed", 0.5, 0.0, 1.0),
            _pick("area", "from_bottom", "from_bottom", "everywhere"),
        ),
        _heat_haze,
    ),
    Effect(
        "delay_grid",
        "distort",
        (_num("tiles", 2, 2, 4, 1), _num("delay", 0.2, 0.05, 1.0)),
        _delay_grid,
    ),
    Effect(
        "tiny_planet",
        "distort",
        (
            _num("zoom", 1.0, 0.5, 2.0),
            _num("spin", 0.0, -1.0, 1.0),
            _pick("style", "planet", "planet", "tunnel"),
        ),
        _tiny_planet,
    ),
    # 1.4.6
    Effect(
        "speed_lines",
        "distort",
        (
            _num("amount", 0.5, 0.0, 1.0),
            _num("clear", 0.45, 0.1, 0.9),
            _num("speed", 0.5, 0.0, 1.0),
            _colour("colour", "#ffffff"),
            _num("cx", 50, 0, 100, 1),
            _num("cy", 50, 0, 100, 1),
        ),
        _speed_lines,
    ),
)

BY_ID: dict[str, Effect] = {e.id: e for e in EFFECTS}


def in_group(group: str) -> tuple[Effect, ...]:
    return tuple(e for e in EFFECTS if e.group == group)


@dataclass(frozen=True, slots=True)
class Window:
    """Where the effect goes: the whole video (start 0, end None, no fade) or
    *start*..*end* seconds, fading in and out over *fade* seconds."""

    start: float = 0.0
    end: float | None = None
    fade: float = 0.0

    @property
    def whole(self) -> bool:
        return self.start <= 0 and self.end is None and self.fade <= 0


WHOLE = Window()

#: how the effect mixes with the picture under it (FFmpeg blend modes)
BLENDS = (
    "normal",
    "screen",
    "multiply",
    "overlay",
    "softlight",
    "hardlight",
    "difference",
    "lighten",
    "darken",
    "addition",
)


@dataclass(frozen=True, slots=True)
class Shape:
    """Where in the picture the effect goes: the whole *frame*, or inside an
    ``ellipse`` / ``rectangle`` centred at (cx, cy) % of the picture, w x h %
    big, its edge softened over *feather* % of its size (*invert*: outside it)."""

    kind: str = "frame"
    cx: float = 50.0
    cy: float = 50.0
    w: float = 50.0
    h: float = 50.0
    feather: float = 20.0
    invert: bool = False

    @property
    def whole(self) -> bool:
        return self.kind == "frame"

    def mask(self) -> str:
        """geq luma formula: 255 where the effect shows, 0 where it doesn't."""
        rx, ry = max(0.005, self.w / 200), max(0.005, self.h / 200)
        dx, dy = f"(X/W-{self.cx / 100:.4f})/{rx:.4f}", f"(Y/H-{self.cy / 100:.4f})/{ry:.4f}"
        d = f"hypot({dx},{dy})" if self.kind == "ellipse" else f"max(abs({dx}),abs({dy}))"
        f = max(0.001, self.feather / 100)
        inside = f"clip((1-{d})/{f:.4f},0,1)"
        return f"255*(1-{inside})" if self.invert else f"255*{inside}"


FRAME = Shape()


def chain(
    effect: Effect,
    values: Values,
    width: int,
    height: int,
    window: Window = WHOLE,
    mix: float = 1.0,
    shape: Shape = FRAME,
    blend: str = "normal",
) -> str:
    """The ``-vf`` chain putting *effect* on the video inside *window* and
    *shape*, mixed in with *blend* at *mix* strength (1 = the effect alone;
    less lets the original show through)."""
    fx = effect.filter(values, width, height)
    mix = min(max(mix, 0.0), 1.0)
    blend = blend if blend in BLENDS else "normal"
    if window.whole and mix >= 1.0 and shape.whole and blend == "normal":
        return fx
    if window.end is not None and window.end <= window.start:
        raise ValueError("The effect has to end after it starts.")
    cut = ""
    if not window.whole:
        cut = f"trim=start={window.start:.3f}" + (f":end={window.end:.3f}" if window.end else "")
        cut += ","
    if blend != "normal":  # the effect blended with the picture it came from
        fx = (
            f"format=gbrp,split[fxbase][fxsrc];[fxsrc]{fx},format=gbrp[fxeff];"
            f"[fxbase][fxeff]blend=all_mode={blend}"
        )
    alpha = f",colorchannelmixer=aa={mix:.3f}" if mix < 1.0 else ""
    if window.fade > 0:
        alpha += f",fade=t=in:st={window.start:.3f}:d={window.fade:.3f}:alpha=1"
        if window.end is not None:
            out_at = max(window.start, window.end - window.fade)
            alpha += f",fade=t=out:st={out_at:.3f}:d={window.fade:.3f}:alpha=1"
    if shape.whole:
        part = f"[fxpart]{cut}{fx},format=yuva420p{alpha}[fxdone]"
    else:  # the shape becomes the effect's alpha channel
        part = (
            f"[fxpart]{cut}{fx},format=yuva420p,split[fxcol][fxmsk];"
            f"[fxmsk]format=gray,geq=lum='{shape.mask()}'[fxshape];"
            f"[fxcol][fxshape]alphamerge{alpha}[fxdone]"
        )
    return f"split[fxall][fxpart];{part};[fxall][fxdone]overlay=eof_action=pass:format=auto"
