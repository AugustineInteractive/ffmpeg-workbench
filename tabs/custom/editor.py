"""Custom tabs: a block's settings window (made from the block kind's fields),
and the tab's "⋯" menu - renaming, its icon and words, the section it sits
in, favourite, copying, sharing and deleting."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import TYPE_CHECKING, Any

from core import custom_tabs as ct
from core import sidebar_layout
from core.i18n import t
from core.scaling import px
from core.tools import Category
from tabs.base_tab import CLR, MONO_FONT, UI_FONT, form_row
from core import custom_manage as manage
from tabs.custom.blocks.base import BlockView, Field
from tabs.custom.blocks.controls import BUTTONS
from tabs.kit import labels
from tabs.kit.tktyped import make_transient

if TYPE_CHECKING:
    from tabs.custom.page import CustomTab

_EXTS = (".mp4", ".mkv", ".mov", ".webm", ".gif", ".mp3", ".m4a", ".wav", ".flac", ".png", ".jpg")
#: the sections a custom tab may sit in, by Category name
SECTIONS = ("CUSTOM", "CUTTING", "SOCIAL", "AUDIO", "TRANSCODER", "VISUALS", "SETTINGS")


class BlockSettings:
    """A window with one input per field of *view*'s kind; Save writes them into
    *block*'s options and calls *saved()*."""

    def __init__(
        self,
        page: tk.Misc,
        block: ct.Block,
        view: type[BlockView],
        design: ct.TabDesign,
        saved: Callable[[], object],
    ) -> None:
        self.block, self.design, self._saved = block, design, saved
        self.win = tk.Toplevel(page)
        self.win.title(t(view.TITLE))
        make_transient(self.win, page)
        form = tk.Frame(self.win, padx=px(16), pady=px(12))
        form.pack(fill="both", expand=True)
        self.read: dict[str, Callable[[], Any]] = {}
        for r, f in enumerate(view.FIELDS):
            widget, self.read[f.key] = self._input(form, f, block.options.get(f.key, f.default))
            form_row(form, 2 * r, t(f.label), widget, pady=4)
            if f.hint:
                tk.Label(
                    form,
                    text=t(f.hint),
                    fg=CLR["fgdim"],
                    font=(UI_FONT, 8),
                    justify="left",
                    wraplength=px(420),
                ).grid(row=2 * r + 1, column=1, sticky="w")
        bar = tk.Frame(self.win, padx=px(16), pady=px(10))
        bar.pack(fill="x")
        tk.Button(bar, text=t("btn.save"), font=(UI_FONT, 10, "bold"), command=self.save).pack(
            side="right"
        )
        tk.Button(bar, text=t("btn.cancel"), relief="flat", command=self.win.destroy).pack(
            side="right", padx=px(8)
        )

    def _input(self, form: tk.Frame, f: Field, value: Any) -> tuple[tk.Widget, Callable[[], Any]]:
        """The input for field *f* (made in *form*), and how to read it."""
        if f.kind in ("lines", "code"):
            box = tk.Text(
                form,
                height=8 if f.kind == "code" else 5,
                width=60,
                wrap="none" if f.kind == "code" else "word",
                font=(MONO_FONT, 10) if f.kind == "code" else (UI_FONT, 10),
            )
            box.insert("1.0", str(value))
            return box, lambda: box.get("1.0", "end-1c")
        if f.kind == "bool":
            ticked = tk.BooleanVar(value=bool(value))
            return tk.Checkbutton(form, variable=ticked), ticked.get
        if f.kind == "buttons":
            return self._buttons(form, list(value or []))
        choices = self._choices(f)
        var = tk.StringVar()
        if choices:
            shown = dict(choices)
            var.set(shown.get(str(value), str(value)))
            combo = ttk.Combobox(
                form,
                textvariable=var,
                values=list(shown.values()),
                state="normal" if f.kind == "ext" else "readonly",
                width=40,
            )
            back = {label: key for key, label in choices}
            return combo, lambda: _typed(f, back.get(var.get(), var.get()))
        var.set(str(value))
        return tk.Entry(form, textvariable=var, width=42), lambda: _typed(f, var.get())

    def _choices(self, f: Field) -> list[tuple[str, str]]:
        if f.kind == "choice":
            return [(k, t(label)) for k, label in f.choices]
        if f.kind == "ext":
            return [(e, e) for e in _EXTS]
        if f.kind == "tool":
            from tabs.custom.blocks.actions import tool_choices

            return [(k, name) for k, name in tool_choices() if k != self.design.id]
        if f.kind == "action":
            return [("", "-")] + [
                (b.uid, f"{i + 1}. {t(_title_key(b))} {b.options.get('label', '')}".strip())
                for i, b in enumerate(self.design.actions())
            ]
        return []

    def _buttons(
        self, form: tk.Frame, chosen: list[str]
    ) -> tuple[tk.Widget, Callable[[], list[str]]]:
        box = tk.Frame(form)
        ticks: list[tuple[str, tk.BooleanVar]] = []
        for i, (button, key) in enumerate(BUTTONS):
            var = tk.BooleanVar(value=button.value in chosen)
            tk.Checkbutton(box, text=t(key), variable=var).grid(
                row=i // 2, column=i % 2, sticky="w"
            )
            ticks.append((button.value, var))
        return box, lambda: [b for b, var in ticks if var.get()]

    def save(self) -> None:
        for key, read in self.read.items():
            self.block.options[key] = read()
        self.win.destroy()
        self._saved()


def _typed(f: Field, text: str) -> Any:
    """*text* as field *f*'s kind of value (as typed, when it isn't a number)."""
    if f.kind in ("int", "float"):
        try:
            number = float(text)
        except ValueError:
            return f.default
        return int(number) if f.kind == "int" else number
    return text


def _title_key(block: ct.Block) -> str:
    from tabs.custom.blocks import VIEWS

    return VIEWS[block.kind].TITLE


class TabMenu:
    """The tab's "⋯" button in *bar*, for *page*."""

    def __init__(self, page: CustomTab, bar: tk.Frame) -> None:
        self.page = page
        button = tk.Menubutton(
            bar, text="⋯", relief="flat", cursor="hand2", font=(UI_FONT, 12, "bold")
        )
        self.menu = tk.Menu(button, tearoff=False, postcommand=self._fill)
        button.configure(menu=self.menu)
        button.pack(side="left", padx=px(6, 0))

    def _fill(self) -> None:
        m, page = self.menu, self.page
        m.delete(0, "end")
        m.add_command(label=t("custom.rename"), command=page.rename)
        m.add_command(label=t("custom.change_icon"), command=self.icon)
        m.add_command(label=t("custom.change_words"), command=self.words)
        sections = tk.Menu(m, tearoff=False)
        self._section = tk.StringVar(m, page.design.category)
        for name in SECTIONS:
            sections.add_radiobutton(
                label=labels.menu_section(Category[name]),
                value=name,
                variable=self._section,
                command=lambda n=name: self.move(n),
            )
        m.add_cascade(label=t("custom.move_to"), menu=sections)
        fav = manage.is_favourite(page.design.id)
        m.add_command(
            label=t("custom.unfavourite") if fav else t("custom.favourite"),
            command=lambda: manage.set_favourite(page.design.id, not fav),
        )
        m.add_command(
            label=t("automation.run_on_folder"),
            command=self.page.run_on_folder,
            state="normal" if page.design.is_step else "disabled",
        )
        m.add_separator()
        m.add_command(label=t("custom.duplicate"), command=self.duplicate)
        m.add_command(label=t("custom.export"), command=self.export)
        m.add_command(label=t("custom.import"), command=self.import_)
        m.add_separator()
        m.add_command(label=t("custom.delete"), command=self.delete)

    def icon(self) -> None:
        icon = simpledialog.askstring(
            t("custom.title"),
            t("custom.icon_ask"),
            initialvalue=self.page.design.icon,
            parent=self.page,
        )
        if icon and icon.strip():
            self.page.design.icon = icon.strip()[:4]
            self.page.retitle()

    def words(self) -> None:
        words = simpledialog.askstring(
            t("custom.title"),
            t("custom.words_ask"),
            initialvalue=self.page.design.blurb,
            parent=self.page,
        )
        if words is not None:
            self.page.design.blurb = words.strip()
            self.page.retitle()

    def move(self, section: str) -> None:
        """Into *section*, wherever the sidebar had put it."""
        tab_id = self.page.design.id
        sidebar_layout.change(lambda layout: sidebar_layout.forget_place(layout, tab_id))
        self.page.design.category = section
        self.page.retitle()

    def duplicate(self) -> None:
        copy = ct.duplicate(self.page.design, t("custom.copy_name", name=self.page.design.name))
        manage.put(copy)
        self.page.open_tab(copy.id)

    def export(self) -> None:
        path = filedialog.asksaveasfilename(
            parent=self.page,
            defaultextension=".ffwtab",
            initialfile=f"{self.page.design.name}.ffwtab",
            filetypes=[(t("custom.tab_files"), "*.ffwtab")],
        )
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(ct.export_text(self.page.design))
            self.page.ctx.log(t("custom.exported", path=path))

    def import_(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.page, filetypes=[(t("custom.tab_files"), "*.ffwtab")]
        )
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as fh:
                design = ct.import_text(fh.read())
        except (OSError, ValueError) as exc:
            messagebox.showerror(
                t("custom.title"), t("custom.import_failed", error=str(exc)), parent=self.page
            )
            return
        manage.put(design)
        self.page.open_tab(design.id)

    def delete(self) -> None:
        if self.page.ask_delete():
            self.page.open_tab("")
