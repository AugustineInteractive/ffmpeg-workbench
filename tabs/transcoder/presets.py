"""
tabs/transcoder/presets.py  -  Preset Manager

Named FFmpeg option templates with {INPUT} and {OUTPUT} placeholders: save,
organise, import/export as JSON and run on a file.

Templates are split into arguments and run directly - never through a shell -
so file names can't inject commands; shell operators (&&, |, >) are refused.
User presets live in the app's config folder.
"""

from __future__ import annotations

import json
import os
import re
import tkinter as tk
from collections.abc import Callable
from functools import partial
from tkinter import messagebox, scrolledtext, ttk

from core import ffmpeg as ff
from core import storage
from core.i18n import Labels, t, t_or
from core.ops import presets as pr
from core.outputs import free_name
from core.scaling import px
from tabs.base_tab import CLR, MONO_FONT, UI_FONT, BaseTab, make_header
from tabs.kit import dialogs
from tabs.kit.tktyped import add_pane, linked_scrollbar, on_write
from tabs.widgets import SaveRow, side_by_side

#: the category filter's "show every category" entry (the others are the presets' own)
ALL_CATEGORIES = "All"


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


def _action_buttons(parent: tk.Misc, actions: list[tuple[str, str, Callable[[], object]]]) -> None:
    """The list's buttons in a row: (text, colour, command) each."""
    row = tk.Frame(parent)
    row.pack(fill="x", padx=px(6), pady=px(6))
    for text, bg, command in actions:
        tk.Button(row, text=text, bg=bg, fg=CLR["fg"], font=(UI_FONT, 8), command=command).pack(
            side="left", padx=px(2)
        )


class PresetManagerTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.editor: dict[str, tk.StringVar] = {}  # the preset editor's fields, by name
        self.presets, warning = pr.load_presets()
        self._selected_idx: int | None = None
        self._build_ui()
        if warning:
            self.after(
                300, lambda: messagebox.showwarning(t("common.warning"), warning, parent=self)
            )

    def _build_ui(self) -> None:
        make_header(self, t("tab.preset_manager"), t("presets.subtitle"), icon="💾")

        # ── Main paned layout ─────────────────────────────────────────────
        paned = side_by_side(self)

        left = tk.Frame(paned, width=px(420))
        right = tk.Frame(paned, width=px(560))
        add_pane(paned, left, px(280))
        add_pane(paned, right, px(320))

        self._build_list(left)
        self._build_editor(right)

        # Seed list
        self._refresh_list()

    # ── Preset list ───────────────────────────────────────────────────────
    def _build_list(self, parent: tk.Misc) -> None:
        tk.Label(parent, text="PRESETS", font=(UI_FONT, 9, "bold"), fg=CLR["fgdim"]).pack(
            anchor="w", padx=px(8), pady=px(6, 2)
        )

        # Filter / search
        search_f = tk.Frame(parent)
        search_f.pack(fill="x", padx=px(6), pady=px(2))
        tk.Label(search_f, text="🔍").pack(side="left")
        self.search_var = tk.StringVar()
        on_write(self.search_var, lambda: self._refresh_list())
        tk.Entry(search_f, textvariable=self.search_var, width=16).pack(
            side="left", fill="x", expand=True, padx=px(4)
        )
        tk.Label(search_f, text=t("presets.category_label")).pack(side="left", padx=px(12, 4))
        self.cat_filter_var = tk.StringVar(value=ALL_CATEGORIES)
        self.cat_cb = ttk.Combobox(
            search_f,
            textvariable=self.cat_filter_var,
            values=[ALL_CATEGORIES],
            state="readonly",
            width=12,
        )
        self.cat_cb.pack(side="left")
        on_write(self.cat_filter_var, lambda: self._refresh_list())

        # Treeview
        cols = ("name", "category")
        # the list and its scroll bar in a frame of their own: packed straight into
        # *parent*, the buttons packed after them landed between the two
        listing = tk.Frame(parent)
        listing.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(
            listing, columns=cols, show="headings", selectmode="browse", height=20
        )
        self.tree.heading("name", text=t("presets.preset_name_col"))
        self.tree.heading("category", text=t("presets.category_col"))
        self.tree.column("name", width=px(270), stretch=True)
        self.tree.column("category", width=px(90))
        self.tree.tag_configure("builtin", foreground="#888888")
        self.tree.tag_configure("custom", foreground="#EEEEEE")

        tsb = linked_scrollbar(listing, self.tree)
        tsb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True, padx=px(6, 0))
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<Double-Button-1>", lambda _e: self.quick.run())

        _action_buttons(
            parent,
            [
                (t_or("presets.quick_run", "▶ Quick Run"), CLR["green"], lambda: self.quick.run()),
                (t_or("presets.delete", "🗑 Delete"), "#3A3A3A", self._delete_selected),
                (t_or("presets.duplicate", "📋 Duplicate"), "#3A3A3A", self._duplicate),
                (t_or("presets.export", "📤 Export"), "#3A3A3A", self._export_presets),
                (t_or("presets.import", "📥 Import"), "#3A3A3A", self._import_presets),
            ],
        )

    # ── Editor panel ──────────────────────────────────────────────────────
    def _build_editor(self, parent: tk.Misc) -> None:
        ef = self._build_preset_form(parent)
        self.quick = QuickRun(ef, self, self._selected_preset)
        self.btn_render, self.console = self.quick.btn, self.quick.console

    def _build_preset_form(self, parent: tk.Misc) -> tk.Frame:
        tk.Label(
            parent, text=t("presets.editor_section"), font=(UI_FONT, 9, "bold"), fg=CLR["fgdim"]
        ).pack(anchor="w", padx=px(8), pady=px(6, 2))

        ef = tk.Frame(parent)
        ef.pack(fill="both", expand=True, padx=px(8))

        fields = [
            (t("presets.name_label"), "ed_name_var", None),
            (
                t("presets.category_label"),
                "ed_cat_var",
                ["Social", "Web", "Compression", "Archive", "Proxy", "Audio", "Custom"],
            ),
            (t_or("presets.description", "Description:"), "ed_desc_var", None),
        ]

        for label, attr, choices in fields:
            row = tk.Frame(ef)
            row.pack(fill="x", pady=px(4))
            tk.Label(row, text=label, width=12, anchor="e").pack(side="left")
            var = tk.StringVar()
            self.editor[attr] = var
            if choices:
                ttk.Combobox(row, textvariable=var, values=choices, width=22).pack(
                    side="left", padx=px(6)
                )
            else:
                tk.Entry(row, textvariable=var, width=24, relief="flat").pack(
                    side="left", fill="x", expand=True, padx=px(6)
                )
        self._build_command_editor(ef)
        self._build_preset_buttons(ef)
        return ef

    def _build_command_editor(self, ef: tk.Frame) -> None:
        """The FFmpeg command, with snippets to insert."""
        # FFmpeg command template
        cmd_lbl = tk.Frame(ef)
        cmd_lbl.pack(fill="x", pady=px(8, 2))
        tk.Label(cmd_lbl, text=t("presets.command_label"), font=(UI_FONT, 9, "bold")).pack(
            side="left"
        )
        tk.Label(
            ef,
            text=t("presets.use_input_and_output_as_placeholders").strip(),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
            justify="left",
            wraplength=px(300),
        ).pack(anchor="w")

        self.ed_cmd_text = scrolledtext.ScrolledText(
            ef, height=7, width=40, font=(MONO_FONT, 9), bg=CLR["bg"], fg="#00FF88", wrap="word"
        )  # width: a starting size - the box fills the pane's width
        self.ed_cmd_text.pack(fill="x", pady=px(2))

        # Help examples
        help_lf = tk.LabelFrame(
            ef, text=f"  {t('presets.quick_insert_section')}  ", padx=px(8), pady=px(4)
        )
        help_lf.pack(fill="x", pady=px(4))
        for i, (label, snippet) in enumerate(pr.SNIPPETS):  # three to a row: they fit
            code = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")
            tk.Button(
                help_lf,
                text=SNIPPET_NAMES.get(code, label),
                bg="#333",
                fg=CLR["fg"],
                font=(UI_FONT, 8),
                command=lambda s=snippet: self._insert_snippet(s),
            ).grid(row=i // 3, column=i % 3, sticky="ew", padx=px(2), pady=px(1))

    def _build_preset_buttons(self, ef: tk.Frame) -> None:
        """Save, delete and test."""
        # Buttons
        act_f = tk.Frame(ef)
        act_f.pack(fill="x", pady=px(8))
        tk.Button(
            act_f,
            text=t("presets.save_button"),
            bg=CLR["accent"],
            fg="black",
            font=(UI_FONT, 10, "bold"),
            command=self._save_preset,
        ).pack(side="left", padx=px(4))
        tk.Button(
            act_f,
            text=t("presets.new_button"),
            bg=CLR["panel"],
            fg=CLR["fg"],
            command=self._new_preset,
        ).pack(side="left", padx=px(4))
        tk.Button(
            act_f,
            text=t("presets.clear_button"),
            bg=CLR["panel"],
            fg=CLR["fg"],
            command=self._clear_editor,
        ).pack(side="left", padx=px(4))

    # ═══════════════════════════════════════════════════════════════════════
    #  List logic
    # ═══════════════════════════════════════════════════════════════════════
    def _selected_preset(self) -> dict[str, str] | None:
        return self.presets[self._selected_idx] if self._selected_idx is not None else None

    def _refresh_list(self) -> None:
        search = self.search_var.get().lower()
        cat = self.cat_filter_var.get()

        # Update category dropdown
        cats = sorted({ALL_CATEGORIES} | {p.get("category", "Custom") for p in self.presets})
        self.cat_cb.config(values=cats)

        self.tree.delete(*self.tree.get_children())
        bi_names = {p["name"] for p in pr.BUILT_IN}
        for i, p in enumerate(self.presets):
            if (
                search
                and search not in p["name"].lower()
                and search not in p.get("description", "").lower()
            ):
                continue
            if cat != ALL_CATEGORIES and p.get("category", "Custom") != cat:
                continue
            tag = "builtin" if p["name"] in bi_names else "custom"
            self.tree.insert(
                "", tk.END, iid=str(i), values=(p["name"], p.get("category", "Custom")), tags=(tag,)
            )

    def _on_select(self, _: object = None) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        idx = int(sel[0])
        self._selected_idx = idx
        p = self.presets[idx]
        self.editor["ed_name_var"].set(p.get("name", ""))
        self.editor["ed_cat_var"].set(p.get("category", "Custom"))
        self.editor["ed_desc_var"].set(p.get("description", ""))
        self.ed_cmd_text.delete("1.0", tk.END)
        self.ed_cmd_text.insert(tk.END, p.get("cmd", ""))
        # Auto-fill output name hint
        src = self.quick.src.get()
        if src:
            base = os.path.splitext(src)[0]
            self.quick.out.set(base + "_preset.mp4")

    def _new_preset(self) -> None:
        self._selected_idx = None
        self._clear_editor()

    def _clear_editor(self) -> None:
        self.editor["ed_name_var"].set("")
        self.editor["ed_cat_var"].set("Custom")
        self.editor["ed_desc_var"].set("")
        self.ed_cmd_text.delete("1.0", tk.END)

    def _insert_snippet(self, s: str) -> None:
        self.ed_cmd_text.insert(tk.INSERT, " " + s + " ")

    def _save_preset(self) -> None:
        name = self.editor["ed_name_var"].get().strip()
        cmd = self.ed_cmd_text.get("1.0", tk.END).strip()
        if not name:
            messagebox.showwarning(t("common.warning"), t("presets.no_name_message"))
            return
        if not cmd:
            messagebox.showwarning(
                t("common.warning"), t("presets.no_command_message"), parent=self
            )
            return
        try:
            pr.check_template(cmd)
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return

        entry = {
            "name": name,
            "category": self.editor["ed_cat_var"].get(),
            "description": self.editor["ed_desc_var"].get(),
            "cmd": cmd,
        }

        bi_names = {p["name"] for p in pr.BUILT_IN}
        if name in bi_names:
            messagebox.showwarning(
                t("common.warning"),
                t("presets.read_only_message"),
            )
            return

        # Update existing or append
        existing = next((i for i, p in enumerate(self.presets) if p["name"] == name), None)
        if existing is not None:
            self.presets[existing] = entry
        else:
            self.presets.append(entry)

        err = pr.save_user_presets(self.presets)
        self._refresh_list()
        if err:
            messagebox.showerror(
                t("common.error"),
                t("presets.the_preset_could_not_be_saved_err", err=err),
                parent=self,
            )
        else:
            messagebox.showinfo(
                t("presets.saved"), t("presets.preset_name_saved", name=name), parent=self
            )

    def _delete_selected(self) -> None:
        if self._selected_idx is None:
            return
        p = self.presets[self._selected_idx]
        bi_names = {p2["name"] for p2 in pr.BUILT_IN}
        if p["name"] in bi_names:
            messagebox.showwarning(t("common.warning"), t("presets.cannot_delete_builtin"))
            return
        if messagebox.askyesno(t("presets.delete"), t("presets.delete_preset_p", p=p["name"])):
            del self.presets[self._selected_idx]
            self._selected_idx = None
            err = pr.save_user_presets(self.presets)
            self._refresh_list()
            if err:
                messagebox.showerror(
                    t("common.error"),
                    t("presets.could_not_save_the_change_err", err=err),
                    parent=self,
                )

    def _duplicate(self) -> None:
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
        err = pr.save_user_presets(self.presets)
        self._refresh_list()
        if err:
            messagebox.showerror(
                t("common.error"), t("presets.could_not_save_the_change_err", err=err), parent=self
            )

    def _export_presets(self) -> None:
        path = dialogs.asksaveasfilename(defaultextension=".json", filetypes=[("JSON", "*.json")])
        if not path:
            return
        bi_names = {p["name"] for p in pr.BUILT_IN}
        mine = [p for p in self.presets if p["name"] not in bi_names] or self.presets
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(mine, f, indent=2, ensure_ascii=False)
        except OSError as exc:
            messagebox.showerror(t("common.error"), str(exc), parent=self)
            return
        messagebox.showinfo(
            t("presets.exported"),
            t(
                "presets.mine_preset_s_exported_to_path",
                mine=len(mine),
                path=os.path.basename(path),
            ),
            parent=self,
        )

    def _import_presets(self) -> None:
        path = dialogs.askopenfilename(filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                new, skipped = pr.read_import(json.load(f), {p["name"] for p in self.presets})
        except (OSError, ValueError) as exc:
            messagebox.showerror(
                t("common.error"), t("presets.could_not_read_the_file_exc", exc=exc), parent=self
            )
            return
        self.presets.extend(new)
        added = len(new)
        err = pr.save_user_presets(self.presets)
        self._refresh_list()
        msg = f"Added {added} new preset(s)."
        if skipped:
            msg += (
                f"\n\nSkipped {len(skipped)} that contain shell commands or no {{INPUT}}/{{OUTPUT}}:\n"
                + "\n".join(skipped[:10])
            )
        if err:
            msg += f"\n\nBut they could not be saved:\n{err}"
        messagebox.showinfo(t("presets.imported"), msg, parent=self)

    # ── Quick run ─────────────────────────────────────────────────────────


class QuickRun:
    """Quick Run: the chosen preset (*preset()*) on one file, now."""

    def __init__(
        self,
        ef: tk.Frame,
        page: BaseTab,
        preset: Callable[[], dict[str, str] | None],
    ) -> None:
        self._page = page
        self._preset = preset
        run_lf = tk.LabelFrame(
            ef, text=f"  {t('presets.quick_run_section')}  ", padx=px(10), pady=px(8)
        )
        run_lf.pack(fill="x", pady=px(6))

        run_row = tk.Frame(run_lf)
        run_row.pack(fill="x")
        tk.Label(run_row, text=t("webm_maker.input")).pack(side="left")
        self.src = tk.StringVar()
        tk.Entry(run_row, textvariable=self.src, width=20, relief="flat").pack(
            side="left", fill="x", expand=True, padx=px(4)
        )
        tk.Button(
            run_row, text="…", command=self._browse, width=2, cursor="hand2", relief="flat"
        ).pack(side="left")

        self.out = tk.StringVar()
        out_row = SaveRow(run_lf, t("encode_queue.output_label"), self.out, kind="media")
        out_row.entry.config(width=12)  # a narrow panel: the box still stretches to fill it
        out_row.pack(fill="x", pady=px(4))

        self.btn = page.make_render_btn(run_lf, t("presets.run_now_button"), self.run)
        self.btn.pack(pady=px(4), fill="x")
        self.sample_btn = tk.Button(
            run_lf,
            text=t("presets.try_a_sample_button", seconds=f"{pr.SAMPLE_SECONDS:g}"),
            bg=CLR["panel"],
            fg=CLR["fg"],
            command=self.try_sample,
        )
        self.sample_btn.pack(pady=px(0, 4), fill="x")
        self.sample_lbl = tk.Label(
            run_lf, text="", fg=CLR["accent"], justify="left", anchor="w", wraplength=px(300)
        )
        self.sample_lbl.pack(fill="x")

        # Console
        self.console = scrolledtext.ScrolledText(  # narrow when it must, wide when it can
            ef, height=6, width=40, bg=CLR["console_bg"], fg="#00FF88", font=(MONO_FONT, 8)
        )
        self.console.pack(fill="both", expand=True, pady=px(4))

    def _browse(self) -> None:
        p = dialogs.askopenfilename(
            filetypes=[("Video", "*.mp4 *.mov *.mkv *.avi *.webm"), ("All", t("ducker.item_2"))]
        )
        if p:
            self.src.set(p)
            chosen = self._preset()
            ext = (chosen.get("ext") if chosen else "") or ".mp4"
            self.out.set(self._page.suggest_output(p, "preset", ext))

    def _chosen(self) -> tuple[dict[str, str], str] | None:
        """The chosen preset and the file to run it on (asked for if not given)."""
        p = self._preset()
        if p is None:
            messagebox.showinfo(t("msg.no_preset_title"), t("msg.select_preset"), parent=self._page)
            return None
        src = self.src.get().strip()
        if not src:
            src = dialogs.askopenfilename(filetypes=[("Video", "*.mp4 *.mov *.mkv *.avi *.webm")])
        if not src:
            return None
        if not os.path.isfile(src):
            messagebox.showwarning(
                t("common.warning"), t("presets.file_not_found_src", src=src), parent=self._page
            )
            return None
        return p, src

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
            messagebox.showwarning(t("common.warning"), str(exc), parent=self._page)
            return
        self.sample_lbl.config(text="")
        self.console.insert(
            tk.END, f"\n▶ Sample of preset: {p['name']}\n$ {' '.join(map(_quote, cmd))}\n\n"
        )
        self.console.see(tk.END)
        self._page.run_ffmpeg(
            cmd,
            self.console,
            on_done=partial(self._sample_done, sample, length, duration),
            btn=self.sample_btn,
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
        self.sample_lbl.config(
            text=t(
                "presets.sample_result",
                name=os.path.basename(sample),
                size=storage.human(size),
                total=storage.human(whole),
            )
        )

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
            messagebox.showwarning(t("common.warning"), str(exc), parent=self._page)
            return
        self.console.insert(
            tk.END, f"\n▶ Running preset: {p['name']}\n$ {' '.join(map(_quote, cmd))}\n\n"
        )
        self.console.see(tk.END)
        self._page.run_ffmpeg(
            cmd,
            self.console,
            on_done=lambda rc: self._page.show_result(rc, out),
            btn=self.btn,
            duration=ff.duration_of(src) or None,
            output=out,
            inputs=[src],
            name=f"Preset: {p['name']}",
        )


def _quote(arg: str) -> str:
    return f'"{arg}"' if (" " in arg or not arg) else arg
