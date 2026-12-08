"""All-in-One Builder: recipes - a step list saved to a file and opened again (on
this video or another).  The file is core/step_list.py's, the same as 1.4's."""

from __future__ import annotations

import json
import os
from typing import Any, Protocol

from core.i18n import t
from core.step_list import Step, recipe_data, steps_from_recipe
from gui.kit import dialogs


class Owner(Protocol):
    @property
    def steps(self) -> list[Step]: ...

    @property
    def src(self) -> str: ...

    @property
    def encoder(self) -> Any: ...

    def log_line(self, msg: str, tag: str = "") -> None: ...


def save(page: Owner) -> None:
    """Ask where, and save *page*'s steps there."""
    if not page.steps:
        dialogs.showinfo(t("tab.all_in_one"), t("builder.no_steps"))
        return
    base = os.path.splitext(os.path.basename(page.src))[0] if page.src else "recipe"
    path = dialogs.ask_save(f"{base} recipe.json", kind="recipe", defaultextension=".json")
    if not path:
        return
    data = recipe_data(page.steps, page.src, page.encoder.codec)
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=1, ensure_ascii=False)
    except OSError as exc:
        dialogs.showerror(t("common.error"), str(exc))
        return
    page.log_line(t("builder.recipe_saved", path=path))


def ask_open(src: str) -> list[Step] | None:
    """Ask for a recipe and read it (for the video *src*); None when none was opened
    (a bad file is explained)."""
    path = dialogs.ask_open("recipe")
    if not path:
        return None
    return read(path, src)


def read(path: str, src: str) -> list[Step] | None:
    try:
        with open(path, encoding="utf-8") as fh:
            return steps_from_recipe(json.load(fh), src)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        dialogs.showerror(t("common.error"), t("builder.recipe_bad", error=str(exc)))
        return None
