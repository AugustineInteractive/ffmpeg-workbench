"""
tabs/kit/settings_panels.py - two pages of Settings (tabs/system/settings/):

* Behaviour - how the app works: the size of everything, hardware encoding and
  decoding, existing files, jobs at once, notifications, sounds, file dialogs, updates;
* Storage - what it keeps on disk (core/storage.py): sizes, emptying the
  temporary files, cache and old logs, removing downloaded models and add-ons.

Each change is saved as soon as it is made.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, ttk
from typing import TypeVar

from core import settings, storage, tasks
from core.errors import InputError
from core.hardware import open_in_explorer
from core.i18n import Labels, t, t_or
from core.scaling import px
from tabs.kit.decode_choice import DecodeChoice
from tabs.kit.tktyped import linked_scrollbar

_T = TypeVar("_T")
SCALES = ("auto", "1.0", "1.25", "1.5", "1.75", "2.0", "2.5", "3.0")
HW_LABELS = Labels(
    "behaviour.hw",
    {
        "auto": "Use the graphics card when it can (recommended)",
        "off": "Never - the processor only",
        "nvenc": "NVIDIA (NVENC)",
        "qsv": "Intel (Quick Sync)",
        "vaapi": "VA-API (Linux, Intel / AMD)",
        "amf": "AMD (AMF)",
        "videotoolbox": "Apple (VideoToolbox)",
    },
)
EXISTING_LABELS = Labels(
    "behaviour.existing",
    {
        "ask": "Ask me",
        "rename": "Keep both - add a number to the new one",
        "overwrite": "Replace it",
    },
)
PLACE_LABELS = Labels(
    "storage.place",
    {
        "temp": "Temporary files",
        "cache": "Cache (previews, tests)",
        "logs": "Logs",
        "models": "Downloaded models",
        "addons": "Add-ons",
    },
)


def _combo(
    parent: tk.Misc, labels: Labels[str], current: str, save: Callable[[str], object]
) -> ttk.Combobox:
    var = tk.StringVar(value=labels.get(current, current))
    box = ttk.Combobox(
        parent, textvariable=var, values=list(labels.values()), state="readonly", width=44
    )
    box.bind("<<ComboboxSelected>>", lambda _e: save(labels.code_of(var.get(), current)))
    return box


class BehaviourPanel(ttk.Frame):
    def __init__(self, parent: tk.Misc, form_row: Callable[..., object]) -> None:
        super().__init__(parent)
        self.status = tk.Label(self, text="", anchor="w")
        body = tk.Frame(self)
        body.pack(fill="x", padx=px(14), pady=px(12))
        row = 0

        def add(label: str, widget: tk.Widget) -> None:
            nonlocal row
            form_row(body, row, label, widget, label_width=30)
            row += 1

        scale = ttk.Combobox(body, values=SCALES, width=10)
        scale.set(settings.UI_SCALE.get())
        scale.bind(
            "<<ComboboxSelected>>",
            lambda _e: self._save(settings.UI_SCALE, scale.get(), restart=True),
        )
        scale.bind("<Return>", lambda _e: self._save(settings.UI_SCALE, scale.get(), restart=True))
        add(t_or("behaviour.scale", "Size of everything (auto, or 1.5 = 150%):"), scale)
        add(
            t_or("behaviour.hardware", "Encode with the graphics card:"),
            _combo(
                body,
                HW_LABELS,
                settings.HW_ENCODE.get(),
                lambda v: self._save(settings.HW_ENCODE, v),
            ),
        )
        add(
            t("behaviour.decode"),
            DecodeChoice(body, lambda v: self._save(settings.HW_DECODE, v)),
        )
        add(
            t_or("behaviour.existing_file", "When the output file already exists:"),
            _combo(
                body,
                EXISTING_LABELS,
                settings.OVERWRITE_POLICY.get(),
                lambda v: self._save(settings.OVERWRITE_POLICY, v),
            ),
        )
        jobs = ttk.Combobox(body, values=("1", "2", "3", "4"), state="readonly", width=4)
        jobs.set(str(settings.MAX_PARALLEL_JOBS.get()))
        jobs.bind(
            "<<ComboboxSelected>>",
            lambda _e: self._save(settings.MAX_PARALLEL_JOBS, int(jobs.get())),
        )
        add(t_or("behaviour.jobs", "Jobs run at the same time:"), jobs)
        for setting, text in (
            (
                settings.LOW_PRIORITY_JOBS,
                t_or(
                    "behaviour.low_priority", "Run jobs at low priority (the computer stays quick)"
                ),
            ),
            (
                settings.NOTIFY_ON_COMPLETE,
                t_or("behaviour.notify", "Tell me (desktop notification) when a job finishes"),
            ),
            (
                settings.PLAY_STARTUP_SOUND,
                t_or("behaviour.sound", "Play the sound when the app opens"),
            ),
            (
                settings.NATIVE_DIALOGS,
                t_or("behaviour.native_dialogs", "Use the system's own Open / Save windows"),
            ),
            (
                settings.CHECK_UPDATES,
                t_or("behaviour.updates", "Check for new versions of FFmpeg and yt-dlp"),
            ),
        ):
            add("", self._check(body, setting, text))
        self.status.pack(fill="x", padx=px(14))

    def _check(self, parent: tk.Misc, setting: settings.Setting[bool], text: str) -> tk.Checkbutton:
        var = tk.BooleanVar(value=setting.get())
        return tk.Checkbutton(
            parent,
            text=text,
            variable=var,
            anchor="w",
            command=lambda: self._save(setting, var.get()),
        )

    def _save(self, setting: settings.Setting[_T], value: _T, *, restart: bool = False) -> None:
        try:
            setting.set(value)
        except InputError as exc:
            self.status.config(text=str(exc))
            return
        text = t_or("behaviour.saved", "Saved.")
        if restart:
            text += "  " + t_or("behaviour.restart", "Restart the app to see the new size.")
        self.status.config(text=text)


class StoragePanel(ttk.Frame):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        tk.Label(
            self,
            text=t_or(
                "storage.intro",
                "What the app keeps on this computer.  Emptying is safe: temporary files in use, "
                "and today's log, are left alone.",
            ),
            anchor="w",
            justify="left",
            wraplength=px(820),
        ).pack(fill="x", padx=px(10), pady=px(8, 4))
        body = tk.Frame(self)
        body.pack(fill="both", expand=True, padx=px(10), pady=px(4))
        self.tree = ttk.Treeview(body, columns=("size", "where"), height=12, selectmode="browse")
        self.tree.heading("#0", text=t_or("storage.what", "What"), anchor="w")
        self.tree.heading("size", text=t_or("storage.size", "Size"), anchor="w")
        self.tree.heading("where", text=t_or("storage.where", "Where"), anchor="w")
        self.tree.column("#0", width=px(260))
        self.tree.column("size", width=px(100), stretch=False)
        self.tree.column("where", width=px(440))
        linked_scrollbar(body, self.tree).pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        bar = tk.Frame(self)
        bar.pack(fill="x", padx=px(10), pady=px(6))
        for text, cmd in (
            (t_or("storage.open", "Open the folder"), self.open_chosen),
            (t_or("storage.empty", "Empty / remove"), self.empty_chosen),
            (t_or("storage.refresh", "Measure again"), self.refresh),
        ):
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=px(2))
        self.total = tk.Label(bar, text="")
        self.total.pack(side="right")
        self.places = {p.key: p for p in storage.places()}
        self.refresh()

    def refresh(self) -> None:
        """Measure every place (in the background: a big models folder takes a moment)."""
        self.total.config(text=t_or("storage.measuring", "Measuring…"))

        def measure() -> list[tuple[storage.Place, int, list[tuple[str, int]]]]:
            out: list[tuple[storage.Place, int, list[tuple[str, int]]]] = []
            for place in self.places.values():
                extra = storage.items(place) if not place.can_clear else []
                out.append((place, storage.size_of(place.path), extra))
            return out

        tasks.submit(measure, on_done=self._show, name="Storage")

    def _show(self, rows: list[tuple[storage.Place, int, list[tuple[str, int]]]]) -> None:
        if not self.winfo_exists():
            return
        self.tree.delete(*self.tree.get_children())
        for place, size, extra in rows:
            self.tree.insert(
                "",
                "end",
                iid=place.key,
                text=PLACE_LABELS[place.key],
                open=True,
                values=(storage.human(size), place.path),
            )
            for name, item_size in extra:
                self.tree.insert(
                    place.key,
                    "end",
                    iid=f"{place.key}/{name}",
                    text=name,
                    values=(storage.human(item_size), ""),
                )
        total = sum(size for _p, size, _e in rows)
        self.total.config(
            text=t_or("storage.total", "In all: {size}").format(size=storage.human(total))
        )

    def _chosen(self) -> tuple[storage.Place, str] | None:
        sel = self.tree.selection()
        if not sel:
            return None
        key, _sep, name = sel[0].partition("/")
        place = self.places.get(key)
        return (place, name) if place is not None else None

    def open_chosen(self) -> None:
        chosen = self._chosen()
        if chosen is not None:
            open_in_explorer(chosen[0].path)

    def empty_chosen(self) -> None:
        chosen = self._chosen()
        if chosen is None:
            return
        place, name = chosen
        if name:
            question = t_or(
                "storage.remove_ask", "Remove {name}?  It can be downloaded again."
            ).format(name=name)
        elif place.can_clear:
            question = t_or("storage.empty_ask", "Empty {what}?").format(
                what=PLACE_LABELS[place.key]
            )
        else:
            messagebox.showinfo(
                PLACE_LABELS[place.key],
                t_or("storage.pick_one", "Choose one of the things inside it to remove it."),
                parent=self,
            )
            return
        if not messagebox.askyesno(PLACE_LABELS[place.key], question, parent=self):
            return
        freed = storage.remove_item(place, name) if name else storage.clear(place)
        self.total.config(
            text=t_or("storage.freed", "Freed {size}.").format(size=storage.human(freed))
        )
        self.after(800, self.refresh)
