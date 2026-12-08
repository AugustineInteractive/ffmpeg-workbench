"""gui/pages/transcoder/presets.py - Preset Manager

Named FFmpeg option templates with {INPUT} and {OUTPUT} placeholders: save,
organise, import/export as JSON and run on a file (or a few seconds of it first,
to see how big the whole result would be).

Templates are split into arguments and run directly - never through a shell -
so file names can't inject commands; shell operators (&&, |, >) are refused
(core/ops/presets.py).  User presets live in the app's config folder.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from functools import partial
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import ffmpeg as ff
from core import storage
from core.i18n import Labels, t
from core.ops import presets as pr
from core.outputs import free_name
from core.tools import ToolId
from gui.kit import dialogs
from gui.kit.page import FileBox, Job, Page, SaveBox
from gui.kit.var import StringVar

#: the category filter's "show every category" entry (the others are the presets' own)
ALL_CATEGORIES = "All"
CATEGORIES = ["Social", "Web", "Compression", "Archive", "Proxy", "Audio", "Custom"]

#: the quick-insert buttons' names, translated (core/ops/presets.py keeps the English)
SNIPPET_NAMES = Labels(
    "presets.snippet",
    {
        "h_264": "H.264",
        "h_265": "H.265",
        "scale_1080p": "Scale 1080p",
        "aac_audio": "AAC audio",
        "copy_all": "Copy all",
        "no_audio": "No audio",
    },
)


def _quote(arg: str) -> str:
    return f'"{arg}"' if (" " in arg or not arg) else arg


def _builtin_names() -> set[str]:
    return {p["name"] for p in pr.BUILT_IN}


class QuickRun(QObject):
    """Quick Run: the chosen preset (*preset()*) on one file, now - or a sample of it."""

    page_part = True
    changed = Signal()

    def __init__(
        self, page: PresetManagerPage, preset: Callable[[], dict[str, str] | None]
    ) -> None:
        super().__init__()
        self._page = page
        self._preset = preset
        self.src = StringVar()
        self.out = StringVar()
        self.src_box = FileBox(self.src, kind="video", on_change=self._source_chosen)
        self.out_box = SaveBox(self.out, kind="media")
        self._sample_text = ""

    def _g_src(self) -> QObject:
        return self.src_box

    def _g_out(self) -> QObject:
        return self.out_box

    def _g_sample(self) -> str:
        return self._sample_text

    sourceBox = Property(QObject, _g_src, constant=True)  # type: ignore[assignment]
    outputBox = Property(QObject, _g_out, constant=True)  # type: ignore[assignment]
    sampleText = Property(str, _g_sample, notify=changed)  # type: ignore[assignment]

    def _source_chosen(self, path: str) -> None:
        chosen = self._preset()
        ext = (chosen.get("ext") if chosen else "") or ".mp4"
        self.out.set(self._page.suggest_output(path, "preset", ext))

    def _chosen(self) -> tuple[dict[str, str], str] | None:
        """The chosen preset and the file to run it on (asked for if not given)."""
        p = self._preset()
        if p is None:
            dialogs.showinfo(t("msg.no_preset_title"), t("msg.select_preset"))
            return None
        src = self.src.get().strip() or dialogs.ask_open("video")
        if not src:
            return None
        if not os.path.isfile(src):
            dialogs.showwarning(t("common.warning"), t("presets.file_not_found_src", src=src))
            return None
        return p, src

    @Slot()
    def try_sample(self) -> None:
        """Run the preset on a few seconds of the file, next to where the whole
        result would go, then say how big the whole file would come out."""
        chosen = self._chosen()
        if chosen is None:
            return
        p, src = chosen
        self.src.set(src)
        ext = p.get("ext") or ".mp4"
        out = self.out.get().strip() or self._page.suggest_output(src, "preset", ext)
        stem, out_ext = os.path.splitext(out)
        sample = free_name(f"{stem}_sample{out_ext or ext}", {os.path.normcase(src)})
        duration = ff.duration_of(src) or 0.0
        start, length = pr.sample_window(duration)
        try:
            cmd = pr.sample_command(p.get("cmd", ""), src, sample, start, length)
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        self._sample_text = ""
        self.changed.emit()
        self._page.log_line(f"\n▶ Sample of preset: {p['name']}\n$ {' '.join(map(_quote, cmd))}\n")
        self._page.run_ffmpeg(
            cmd,
            on_done=partial(self._sample_done, sample, length, duration),
            btn=self._page.sample_job,
            duration=length,
            output=sample,
            inputs=[src],
            name=f"Preset sample: {p['name']}",
        )

    def _sample_done(self, sample: str, length: float, duration: float, rc: int) -> None:
        if rc != 0 or not os.path.isfile(sample):
            self._page.show_result(rc, sample)
            return
        size = os.path.getsize(sample)
        whole = pr.estimated_size(size, length, duration)
        self._sample_text = t(
            "presets.sample_result",
            name=os.path.basename(sample),
            size=storage.human(size),
            total=storage.human(whole),
        )
        self.changed.emit()

    def run(self) -> None:
        chosen = self._chosen()
        if chosen is None:
            return
        p, src = chosen
        ext = p.get("ext") or ".mp4"
        out = self.out.get().strip() or self._page.suggest_output(src, "preset", ext)
        out = self._page.confirm_output(out, [src], default_ext=ext)
        if not out:
            return
        self.src.set(src)
        self.out.set(out)
        try:
            cmd = pr.build_command(p.get("cmd", ""), src, out)
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        self._page.log_line(f"\n▶ Running preset: {p['name']}\n$ {' '.join(map(_quote, cmd))}\n")
        self._page.run_ffmpeg(
            cmd,
            on_done=lambda rc: self._page.show_result(rc, out),
            duration=ff.duration_of(src) or None,
            output=out,
            inputs=[src],
            name=f"Preset: {p['name']}",
        )


class PresetManagerPage(Page):
    TOOL = ToolId.PRESET_MANAGER

    listChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.presets, warning = pr.load_presets()
        self._selected_idx: int | None = None
        self.search_var = StringVar()
        self.cat_filter_var = StringVar(ALL_CATEGORIES)
        self.editor: dict[str, StringVar] = {
            "ed_name_var": StringVar(),
            "ed_cat_var": StringVar(),
            "ed_desc_var": StringVar(),
        }
        self.cmd_text = StringVar()  # the FFmpeg command template being edited
        self.sample_job = Job(self.cancel_render)
        self.quick = QuickRun(self, self._selected_preset)
        for var in (self.search_var, self.cat_filter_var):
            var.trace_add("write", lambda *_: self.listChanged.emit())
        self.main_action = self.quick.run
        if warning:
            self.after(300, lambda: dialogs.showwarning(t("common.warning"), warning))

    # what the QML shows ────────────────────────────────────────────────────
    def _g_rows(self) -> list[dict[str, Any]]:
        search = self.search_var.get().lower()
        cat = self.cat_filter_var.get()
        builtin = _builtin_names()
        rows: list[dict[str, Any]] = []
        for i, p in enumerate(self.presets):
            if (
                search
                and search not in p["name"].lower()
                and search not in p.get("description", "").lower()
            ):
                continue
            if cat != ALL_CATEGORIES and p.get("category", "Custom") != cat:
                continue
            rows.append(
                {
                    "index": i,
                    "name": p["name"],
                    "category": p.get("category", "Custom"),
                    "description": p.get("description", ""),
                    "builtin": p["name"] in builtin,
                    "selected": i == self._selected_idx,
                }
            )
        return rows

    def _g_categories(self) -> list[str]:
        return sorted({ALL_CATEGORIES} | {p.get("category", "Custom") for p in self.presets})

    def _g_snippets(self) -> list[dict[str, str]]:
        out: list[dict[str, str]] = []
        for label, snippet in pr.SNIPPETS:
            code = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")
            out.append({"text": SNIPPET_NAMES.get(code, label), "snippet": snippet})
        return out

    def _g_edit_cats(self) -> list[str]:
        return CATEGORIES

    def _g_editor_vars(self) -> dict[str, QObject]:
        return dict(self.editor)

    def _g_sample_try(self) -> str:
        return t("presets.try_a_sample_button", seconds=f"{pr.SAMPLE_SECONDS:g}")

    rows = Property("QVariantList", _g_rows, notify=listChanged)  # type: ignore[assignment]
    categories = Property("QVariantList", _g_categories, notify=listChanged)  # type: ignore[assignment]
    snippets = Property("QVariantList", _g_snippets, constant=True)  # type: ignore[assignment]
    editCategories = Property("QVariantList", _g_edit_cats, constant=True)  # type: ignore[assignment]
    sampleTry = Property(str, _g_sample_try, constant=True)  # type: ignore[assignment]
    editorVars = Property("QVariantMap", _g_editor_vars, constant=True)  # type: ignore[assignment]

    # ── the list ──────────────────────────────────────────────────────────
    def _selected_preset(self) -> dict[str, str] | None:
        return self.presets[self._selected_idx] if self._selected_idx is not None else None

    @Slot(int)
    def select(self, idx: int) -> None:
        if not 0 <= idx < len(self.presets):
            return
        self._selected_idx = idx
        p = self.presets[idx]
        self.editor["ed_name_var"].set(p.get("name", ""))
        self.editor["ed_cat_var"].set(p.get("category", "Custom"))
        self.editor["ed_desc_var"].set(p.get("description", ""))
        self.cmd_text.set(p.get("cmd", ""))
        src = self.quick.src.get()
        if src:  # the output's name follows
            self.quick.out.set(os.path.splitext(src)[0] + "_preset.mp4")
        self.listChanged.emit()

    @Slot()
    def new_preset(self) -> None:
        self._selected_idx = None
        self.clear_editor()
        self.listChanged.emit()

    @Slot()
    def clear_editor(self) -> None:
        self.editor["ed_name_var"].set("")
        self.editor["ed_cat_var"].set("Custom")
        self.editor["ed_desc_var"].set("")
        self.cmd_text.set("")

    @Slot()
    def quick_run(self) -> None:
        self.quick.run()

    def _saved(self, err: str, done: str = "") -> None:
        """After the presets file was written: the list again, and how it went."""
        self.listChanged.emit()
        if err:
            dialogs.showerror(
                t("common.error"), t("presets.could_not_save_the_change_err", err=err)
            )
        elif done:
            dialogs.showinfo(t("presets.saved"), done)

    @Slot()
    def save_preset(self) -> None:
        name = self.editor["ed_name_var"].get().strip()
        cmd = self.cmd_text.get().strip()
        if not name:
            dialogs.showwarning(t("common.warning"), t("presets.no_name_message"))
            return
        if not cmd:
            dialogs.showwarning(t("common.warning"), t("presets.no_command_message"))
            return
        try:
            pr.check_template(cmd)
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        if name in _builtin_names():
            dialogs.showwarning(t("common.warning"), t("presets.read_only_message"))
            return
        entry = {
            "name": name,
            "category": self.editor["ed_cat_var"].get(),
            "description": self.editor["ed_desc_var"].get(),
            "cmd": cmd,
        }
        existing = next((i for i, p in enumerate(self.presets) if p["name"] == name), None)
        if existing is not None:
            self.presets[existing] = entry
        else:
            self.presets.append(entry)
        err = pr.save_user_presets(self.presets)
        self.listChanged.emit()
        if err:
            dialogs.showerror(
                t("common.error"), t("presets.the_preset_could_not_be_saved_err", err=err)
            )
        else:
            dialogs.showinfo(t("presets.saved"), t("presets.preset_name_saved", name=name))

    @Slot()
    def delete_selected(self) -> None:
        p = self._selected_preset()
        if p is None or self._selected_idx is None:
            return
        if p["name"] in _builtin_names():
            dialogs.showwarning(t("common.warning"), t("presets.cannot_delete_builtin"))
            return
        if dialogs.askyesno(t("presets.delete"), t("presets.delete_preset_p", p=p["name"])):
            del self.presets[self._selected_idx]
            self._selected_idx = None
            self._saved(pr.save_user_presets(self.presets))

    @Slot()
    def duplicate(self) -> None:
        if self._selected_idx is None:
            return
        p = dict(self.presets[self._selected_idx])
        names = {x["name"] for x in self.presets}
        base, n = p["name"] + " (copy)", 2
        p["name"] = base
        while p["name"] in names:
            p["name"] = f"{base} {n}"
            n += 1
        self.presets.append(p)
        self._saved(pr.save_user_presets(self.presets))

    @Slot()
    def export_presets(self) -> None:
        path = dialogs.ask_save("presets.json", kind="preset", defaultextension=".json")
        if not path:
            return
        builtin = _builtin_names()
        mine = [p for p in self.presets if p["name"] not in builtin] or self.presets
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(mine, f, indent=2, ensure_ascii=False)
        except OSError as exc:
            dialogs.showerror(t("common.error"), str(exc))
            return
        dialogs.showinfo(
            t("presets.exported"),
            t(
                "presets.mine_preset_s_exported_to_path",
                mine=len(mine),
                path=os.path.basename(path),
            ),
        )

    @Slot()
    def import_presets(self) -> None:
        path = dialogs.ask_open("preset")
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                new, skipped = pr.read_import(json.load(f), {p["name"] for p in self.presets})
        except (OSError, ValueError) as exc:
            dialogs.showerror(t("common.error"), t("presets.could_not_read_the_file_exc", exc=exc))
            return
        self.presets.extend(new)
        err = pr.save_user_presets(self.presets)
        self.listChanged.emit()
        msg = f"Added {len(new)} new preset(s)."
        if skipped:
            msg += (
                f"\n\nSkipped {len(skipped)} that contain shell commands or no {{INPUT}}/{{OUTPUT}}:\n"
                + "\n".join(skipped[:10])
            )
        if err:
            msg += f"\n\nBut they could not be saved:\n{err}"
        dialogs.showinfo(t("presets.imported"), msg)

    def load_file(self, path: str) -> bool:
        """A dropped file is the one Quick Run works on."""
        self.quick.src.set(path)
        self.quick.src_box.flush()
        return True
