"""All-in-One Builder: what the page says about its steps - each step's row, how
they'll be joined into FFmpeg runs, and the commands those runs are."""

from __future__ import annotations

from typing import Any

from core import ffmpeg as ff
from core import sidebar_layout
from core import step_catalog as catalog
from core.i18n import t
from core.ops import chain
from core.step_list import Step, summary
from gui import icons, registry
from gui.tools import section_title

QUICK_ICON = "sliders-horizontal"


def icon(kind: str) -> str:
    """A step kind's icon (Lucide)."""
    if kind == catalog.QUICK:
        return QUICK_ICON
    if kind == catalog.OWN_COMMAND:
        return "terminal"
    if kind == catalog.OWN_PYTHON:
        return "code"
    return icons.tool(kind)


def rows(steps: list[Step]) -> list[dict[str, Any]]:
    """Every step as its row shows it."""
    return [
        {
            "uid": s.uid,
            "n": i + 1,
            "name": catalog.name(s.kind),
            "icon": icon(s.kind),
            "summary": summary(s),
            "problem": bool(s.problem),
            "check": s.check and not s.problem,
        }
        for i, s in enumerate(steps)
    ]


def menu() -> list[dict[str, Any]]:
    """The "Add a step" menu: Quick adjustments, then every step tool by sidebar section."""
    layout = sidebar_layout.load()
    quick = {
        "kind": catalog.QUICK,
        "name": catalog.name(catalog.QUICK),
        "icon": QUICK_ICON,
        "ready": _ready(catalog.QUICK),
    }
    out: list[dict[str, Any]] = [{"heading": "", "icon": "", "items": [quick]}]
    for category, kinds in catalog.groups():
        out.append(
            {
                "heading": section_title(category.name, layout),
                "icon": icons.section(category.name),
                "items": [
                    {"kind": k, "name": catalog.name(k), "icon": icon(k), "ready": _ready(k)}
                    for k in kinds
                ],
            }
        )
    return out


def _ready(kind: str) -> bool:
    """*kind*'s page is in this window (while 1.5's pages are being made)."""
    return registry.spec_for(kind) is not None


def plan_text(steps: list[Step], passes: list[chain.Pass] | None) -> tuple[str, str]:
    """What the plan line says, and its tone ("ok", or "" while steps aren't ready)."""
    n = len(steps)
    if not n:
        return "", ""
    if passes is None:
        return t("builder.plan_pending"), ""
    if len(passes) == 1:
        return (t("builder.plan_one", n=n) if n > 1 else t("builder.plan_single")), "ok"
    alone = [catalog.name(steps[p.steps[0]].kind) for p in passes if p.note]
    text = t("builder.plan_more", runs=len(passes), steps=", ".join(dict.fromkeys(alone)) or "-")
    return text, "ok"


def commands(steps: list[Step], passes: list[chain.Pass]) -> str:
    """The FFmpeg runs, each under the steps it holds."""
    lines: list[str] = []
    for p in passes:
        names = ", ".join(f"{k + 1}. {catalog.name(steps[k].kind)}" for k in p.steps)
        lines.append(f"# {names}")
        if p.run is not None:
            lines.append("#   " + t("builder.own_job"))
        lines += [ff.format_cmd(c) for c in p.cmds]
        lines.append("")
    return "\n".join(lines)
