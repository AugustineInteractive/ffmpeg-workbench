"""
tabs/kit/my_presets.py - "★ My presets" in every tool's header.

A small menu at the right of each page's header: the person's own presets
for this tool (choosing one puts its settings back), "Save current settings
as a preset...", "Manage my presets..." (rename, delete, put them in order),
and job files - the settings plus the files, saved to a file of its own and
opened again later (or run with ``--job`` from the command line).

The settings are read and set the way the All-in-One Builder keeps a step
(tabs/kit/settings_capture.py); what is kept, and where, is
core/user_presets.py.  Tools with a preset drop-down of their own also list
the person's presets in it (:func:`join_dropdown`).
"""

from __future__ import annotations

import contextlib
import logging
import os
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, simpledialog, ttk
from typing import Any

from core import user_presets as up
from core.i18n import t
from core.scaling import px
from tabs.kit import settings_capture as sc
from tabs.kit.tktyped import selected_rows

logger = logging.getLogger("crossfader.my_presets")

#: Marks the person's own presets in a tool's drop-down.
MINE = "★ "
#: Every header menu, by its button's path (tests find them here).
MENUS: dict[str, PresetMenu] = {}


# ── which tool, which page ───────────────────────────────────────────────────


def page_of(widget: tk.Misc) -> tk.Misc | None:
    """The tool page *widget* is on (the nearest BaseTab above it)."""
    from tabs.base_tab import BaseTab

    w: tk.Misc | None = widget
    while w is not None:
        if isinstance(w, BaseTab):
            return w
        w = getattr(w, "master", None)
    return None


def tool_key(page: object) -> str:
    """What *page*'s presets are kept under: its tool id (a custom tab's own id)."""
    design = getattr(page, "design", None)
    own_id = getattr(design, "id", None)
    if isinstance(own_id, str) and own_id:
        return own_id
    from tabs.registry import PAGES

    cls = type(page)
    for tool, lazy in PAGES.items():
        if getattr(lazy, "_cls", None) is cls or (
            getattr(lazy, "module", None) == cls.__module__
            and getattr(lazy, "cls_name", None) == cls.__name__
        ):
            return str(tool.value)
    return cls.__name__


def apply(page: tk.Misc, preset: up.Preset) -> None:
    """Put *preset*'s settings on *page* (the page's files stay as they are)."""
    sc.restore(page, preset.settings)
    for cb in _JOINED.get(str(page), ()):
        with contextlib.suppress(tk.TclError):
            cb()


def current(page: tk.Misc) -> dict[str, Any]:
    return sc.snapshot(page)


# ── the header menu ──────────────────────────────────────────────────────────


class PresetMenu:
    """The "★ My presets" button and its menu, in a page's header."""

    def __init__(self, parent: tk.Misc, bg: str, fg: str, font: Any) -> None:
        self.button = tk.Menubutton(
            parent, text=t("my_presets.button"), bg=bg, fg=fg, activebackground=bg,
            activeforeground=fg, font=font, relief="flat", cursor="hand2",
            padx=px(8), pady=px(2),
        )  # fmt: skip
        self.menu = tk.Menu(self.button, tearoff=False, postcommand=self.fill)
        self.button.configure(menu=self.menu)
        MENUS[str(self.button)] = self
        self._label = t("my_presets.button")

    def page(self) -> tk.Misc | None:
        return page_of(self.button)

    def settle(self) -> None:
        """Once the page is built: hide the menu where there is no tool (Home,
        Settings), else list the person's presets in the tool's own preset drop-down
        and let every drop-down be put in the person's order (tabs/kit/reorder.py)."""
        page = self.page()
        if page is None or tool_key(page) in NOT_TOOLS:
            with contextlib.suppress(tk.TclError):
                self.button.pack_forget()
            return
        for combo in preset_dropdowns(page):
            join_dropdown(page, combo)
        from tabs.kit import reorder  # (it reads this module: imported late)

        reorder.attach(page)

    def fill(self) -> None:
        page = self.page()
        self.menu.delete(0, "end")
        if page is None:
            return
        tool = tool_key(page)
        mine = up.presets(tool)
        if mine:
            for p in mine:
                self.menu.add_command(label=p.name, command=lambda p=p: self.use(p))
        else:
            self.menu.add_command(label=t("my_presets.none_yet"), state="disabled")
        self.menu.add_separator()
        self.menu.add_command(label=t("my_presets.save"), command=self.save)
        self.menu.add_command(
            label=t("my_presets.manage"),
            command=self.manage,
            state="normal" if mine else "disabled",
        )
        self.menu.add_separator()
        self.menu.add_command(label=t("my_presets.save_job"), command=self.save_job)
        self.menu.add_command(label=t("my_presets.open_job"), command=self.open_job)

    def use(self, preset: up.Preset) -> None:
        page = self.page()
        if page is None:
            return
        apply(page, preset)
        self.flash(MINE + preset.name)

    def flash(self, text: str) -> None:
        with contextlib.suppress(tk.TclError):
            self.button.configure(text=text)
            self.button.after(2500, lambda: self._reset())

    def _reset(self) -> None:
        with contextlib.suppress(tk.TclError):
            self.button.configure(text=self._label)

    def save(self) -> None:
        page = self.page()
        if page is None:
            return
        save_as_preset(page)
        self.flash("✔ " + t("my_presets.saved"))

    def manage(self) -> None:
        page = self.page()
        if page is not None:
            ManageDialog(page, tool_key(page))

    def save_job(self) -> None:
        page = self.page()
        if page is not None:
            save_job_file(page)

    def open_job(self) -> None:
        page = self.page()
        if page is not None:
            open_job_file(page)


def save_as_preset(page: tk.Misc) -> up.Preset | None:
    """Ask for a name and keep *page*'s settings under it (None when cancelled)."""
    tool = tool_key(page)
    name = simpledialog.askstring(
        t("my_presets.save_title"), t("my_presets.name_prompt"), parent=page
    )
    name = up.clean_name(name or "")
    if not name:
        return None
    if up.find(tool, name) is not None and not messagebox.askyesno(
        t("my_presets.save_title"), t("my_presets.replace_ask", name=name), parent=page
    ):
        return None
    preset = up.save(tool, name, current(page))
    for cb in _JOINED.get(str(page), ()):
        with contextlib.suppress(tk.TclError):
            cb()
    return preset


def _files_on(page: tk.Misc) -> list[str]:
    """The existing files *page*'s settings point at (its video and the like)."""
    vals = sc.snapshot(page)["vars"].values()
    return [v for v in vals if isinstance(v, str) and up.looks_like_file(v) and os.path.isfile(v)]


def save_job_file(page: tk.Misc) -> str:
    from tabs.kit import dialogs

    tool = tool_key(page)
    path = dialogs.ask_save(
        f"{tool}{up.JOB_EXT}", kind="job", defaultextension=up.JOB_EXT,
        title=t("my_presets.save_job"), parent=page,
    )  # fmt: skip
    if not path:
        return ""
    job = up.Job(tool=tool, settings=up.normalise(current(page)), inputs=_files_on(page))
    try:
        up.write_job(job, path)
    except OSError as exc:
        messagebox.showerror(t("my_presets.save_job"), str(exc), parent=page)
        return ""
    return path


def open_job_file(page: tk.Misc, path: str = "") -> bool:
    """Open a job file: its tool's page, with the job's settings and files."""
    from tabs.kit import dialogs

    path = path or dialogs.ask_open("job", title=t("my_presets.open_job"), parent=page)
    if not path:
        return False
    try:
        job = up.read_job(path)
    except (OSError, ValueError) as exc:
        messagebox.showerror(
            t("my_presets.open_job"), t("my_presets.not_a_job", why=exc), parent=page
        )
        return False
    target: Any = page
    if job.tool != tool_key(page):
        goto: Callable[[str], Any] | None = getattr(page, "goto_tool", None)
        target = goto(job.tool) if goto else None
        if target is None:
            messagebox.showerror(
                t("my_presets.open_job"), t("my_presets.no_such_tool", tool=job.tool), parent=page
            )
            return False
    if job.inputs and os.path.isfile(job.inputs[0]):
        with contextlib.suppress(Exception):
            target.load_file(job.inputs[0])
    sc.restore(target, job.settings)
    return True


# ── the tool's own drop-down ─────────────────────────────────────────────────

#: Pages that aren't tools (no settings of their own to keep).
NOT_TOOLS = frozenset({"home", "settings", "start"})


def preset_dropdowns(page: tk.Misc) -> list[ttk.Combobox]:
    """*page*'s own preset drop-downs: read-only drop-downs whose setting is a preset."""
    preset_vars = {str(v) for k, v in sc.variables(page).items() if "preset" in k.lower()}
    out: list[ttk.Combobox] = []
    stack: list[tk.Misc] = [page]
    while stack:
        w = stack.pop()
        stack.extend(w.winfo_children())
        if isinstance(w, ttk.Combobox):
            with contextlib.suppress(tk.TclError):
                if (
                    str(w.cget("textvariable")) in preset_vars
                    and str(w.cget("state")) == "readonly"
                    and not is_speed_list([str(v) for v in w.cget("values") or ()])
                ):
                    out.append(w)
    return out


#: An encoder's speed presets (x264/x265 and friends): a "preset" drop-down that
#: isn't a list of a tool's settings, so the person's own presets don't belong in it.
_SPEEDS = frozenset(
    [
        "ultrafast",
        "superfast",
        "veryfast",
        "faster",
        "fast",
        "medium",
        "slow",
        "slower",
        "veryslow",
        "placebo",
    ]
)


def is_speed_list(values: list[str]) -> bool:
    """True when most of *values* are encoder speed presets ("fast", "medium (default)"...)."""
    words = [v.split()[0].strip("()").lower() for v in values if v.split()]
    return bool(words) and sum(w in _SPEEDS for w in words) * 2 > len(words)


#: Pages whose own preset drop-down lists the person's presets: what refreshes them.
_JOINED: dict[str, list[Callable[[], object]]] = {}


def join_dropdown(page: tk.Misc, combo: ttk.Combobox) -> None:
    """List the person's presets in *page*'s own preset drop-down *combo* (marked ★,
    after the built-in ones).  Choosing one puts its settings back; the tool's own
    handling of its drop-down never sees it."""
    base: list[str] = [str(v) for v in combo.cget("values") or ()]
    tag = f"mypresets{id(combo)}"

    def refresh() -> None:
        from tabs.kit import reorder  # (it reads this module: imported late)

        mine = [MINE + n for n in up.names(tool_key(page))]
        combo.configure(values=[*base, *mine])
        reorder.rearrange(combo)  # in the person's order, if they gave it one

    def chosen(_e: object) -> str | None:
        text = combo.get()
        if not text.startswith(MINE):
            return None
        preset = up.find(tool_key(page), text[len(MINE) :])
        if preset is not None:
            sc.restore(page, preset.settings)
            with contextlib.suppress(tk.TclError):
                combo.set(text)
        return "break"  # the tool's own handler would not know this entry

    combo.bind_class(tag, "<<ComboboxSelected>>", chosen)
    combo.bindtags((tag, *combo.bindtags()))
    _JOINED.setdefault(str(page), []).append(refresh)
    refresh()


# ── managing them ────────────────────────────────────────────────────────────


class ManageDialog:
    """Rename, delete and order one tool's presets."""

    def __init__(self, page: tk.Misc, tool: str) -> None:
        self.page, self.tool = page, tool
        self.win = tk.Toplevel(page)
        self.win.title(t("my_presets.manage_title"))
        self.win.transient(page.winfo_toplevel())
        body = tk.Frame(self.win, padx=px(14), pady=px(12))
        body.pack(fill="both", expand=True)
        tk.Label(body, text=t("my_presets.manage_hint"), justify="left", anchor="w").pack(
            fill="x", pady=px(0, 8)
        )
        row = tk.Frame(body)
        row.pack(fill="both", expand=True)
        self.list = tk.Listbox(row, height=12, width=40, exportselection=False)
        self.list.pack(side="left", fill="both", expand=True)
        side = tk.Frame(row)
        side.pack(side="left", fill="y", padx=px(10, 0))
        for key, fn in (
            ("my_presets.up", lambda: self.move(-1)),
            ("my_presets.down", lambda: self.move(1)),
            ("my_presets.rename", self.rename),
            ("my_presets.delete", self.delete),
        ):
            tk.Button(side, text=t(key), command=fn, width=12).pack(fill="x", pady=px(2))
        tk.Button(body, text=t("my_presets.close"), command=self.win.destroy).pack(
            anchor="e", pady=px(10, 0)
        )
        self.reload()

    def reload(self, select: int = 0) -> None:
        self.list.delete(0, "end")
        for name in up.names(self.tool):
            self.list.insert("end", name)
        if self.list.size():
            self.list.selection_set(min(select, self.list.size() - 1))
        for cb in _JOINED.get(str(self.page), ()):
            with contextlib.suppress(tk.TclError):
                cb()

    def chosen(self) -> int | None:
        sel = selected_rows(self.list)
        return sel[0] if sel else None

    def move(self, step: int) -> None:
        i = self.chosen()
        names = up.names(self.tool)
        if i is None or not 0 <= i + step < len(names):
            return
        names[i], names[i + step] = names[i + step], names[i]
        up.reorder(self.tool, names)
        self.reload(i + step)

    def rename(self) -> None:
        i = self.chosen()
        if i is None:
            return
        old = up.names(self.tool)[i]
        new = simpledialog.askstring(
            t("my_presets.rename"), t("my_presets.name_prompt"), initialvalue=old, parent=self.win
        )
        if not new or up.clean_name(new) == old:
            return
        try:
            up.rename(self.tool, old, new)
        except ValueError:
            messagebox.showwarning(
                t("my_presets.rename"), t("my_presets.name_taken"), parent=self.win
            )
            return
        self.reload(i)

    def delete(self) -> None:
        i = self.chosen()
        if i is None:
            return
        name = up.names(self.tool)[i]
        if messagebox.askyesno(
            t("my_presets.delete"), t("my_presets.delete_ask", name=name), parent=self.win
        ):
            up.delete(self.tool, name)
            self.reload(i)
