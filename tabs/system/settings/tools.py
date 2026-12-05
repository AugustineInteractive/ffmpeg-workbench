"""Settings: the FFmpeg page (which programs the app uses, their versions) and the
defaults for new jobs."""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk

from core import settings, tasks
from core.hardware import (
    binaries_dir,
    get_local_version,
    open_in_explorer,
)
from core.i18n import (
    t,
    t_or,
)
from core.scaling import px
from core.settings import update
from tabs.base_tab import CLR, MONO_FONT, UI_FONT
from tabs.kit import dialogs
from tabs.kit.widgets import ChoiceBox
from tabs.system.settings.shared import START_CHOICES
from tabs.system.settings.state import SettingsState
from tabs.widgets import FolderRow


class ToolsPart(SettingsState):
    """Settings: the FFmpeg page (which programs the app uses, their versions) and the"""

    # ─── FFmpeg Management ────────────────────────────────────────────────────
    def _build_ffmpeg_tab(self, nb: ttk.Notebook) -> None:
        f = ttk.Frame(nb)
        nb.add(f, text=t("advanced_settings.ffmpeg"))

        tk.Label(f, text=t("adv.ffmpeg_management"), font=(UI_FONT, 12, "bold")).pack(
            pady=px(20, 10)
        )

        ver_f = tk.LabelFrame(
            f, text=f"  {t('advanced_settings.version_status_section')}  ", padx=px(15), pady=px(10)
        )
        ver_f.pack(fill="x", padx=px(20), pady=px(8))

        self.local_ver_lbl = tk.Label(
            ver_f, text=t("advanced_settings.local_checking"), font=(MONO_FONT, 11)
        )
        self.local_ver_lbl.pack(anchor="w")
        self.online_ver_lbl = tk.Label(
            ver_f, text=t("advanced_settings.online_checking"), font=(MONO_FONT, 11)
        )
        self.online_ver_lbl.pack(anchor="w")

        tk.Label(
            ver_f,
            text=t("advanced_settings.the_app_ships_the_ffmpeg_build_every"),
            fg=CLR["fgdim"],
            wraplength=px(640),
            justify="left",
        ).pack(anchor="w", pady=px(4, 0))
        btn_row = tk.Frame(ver_f)
        btn_row.pack(anchor="w", pady=px(8))
        tk.Button(
            btn_row,
            text=t("advanced_settings.open_bin_folder"),
            bg=CLR["panel"],
            fg=CLR["fg"],
            command=self._open_bin,
        ).pack(side="left", padx=px(4))

        cust_f = tk.LabelFrame(
            f, text=f"  {t('advanced_settings.custom_ffmpeg_section')}  ", padx=px(15), pady=px(10)
        )
        cust_f.pack(fill="x", padx=px(20), pady=px(5))
        tk.Label(cust_f, text=t("adv.ffmpeg_path_label"), fg=CLR["fgdim"]).pack(anchor="w")
        path_row = tk.Frame(cust_f)
        path_row.pack(fill="x", pady=px(4))
        self.ffmpeg_path_var = tk.StringVar(value=self.settings.get("ffmpeg_path_override", ""))
        tk.Entry(path_row, textvariable=self.ffmpeg_path_var, width=60).pack(side="left")
        tk.Button(
            path_row,
            text=t("btn.browse"),
            command=lambda: self._browse_binary("ffmpeg_path_override", self.ffmpeg_path_var),
        ).pack(side="left", padx=px(6))

        self.upd_console = scrolledtext.ScrolledText(
            f, height=8, bg=CLR["console_bg"], fg="#00FF88", font=(MONO_FONT, 9)
        )
        self.upd_console.pack(fill="both", expand=True, padx=px(20), pady=px(8))

        tasks.submit(self._check_versions)

    def _check_versions(self) -> None:
        from core import updater
        from core.hardware import find_binary

        local = get_local_version()
        path = find_binary("ffmpeg") or ""
        where = (
            t_or("settings.bundled_with_the_app", "bundled with the app")
            if updater.is_app_managed(path)
            else f"your own copy: {path}"
        )
        self.after(
            0,
            lambda: self.local_ver_lbl.config(
                text=t("advanced_settings.ffmpeg_local", local=local)
            ),
        )
        self.after(0, lambda: self.online_ver_lbl.config(text=where))

    def _open_bin(self) -> None:
        bin_dir = binaries_dir()
        if not open_in_explorer(bin_dir):
            messagebox.showinfo(t("advanced_settings.bin_folder"), bin_dir)

    def _browse_binary(self, key: str, var: tk.StringVar) -> None:
        p = dialogs.askopenfilename(
            filetypes=[("Program", "*.exe")] if os.name == "nt" else [("All files", "*")]
        )
        if p:
            var.set(p)
            self.settings[key] = p
            update({key: p})

    # ─── Defaults ─────────────────────────────────────────────────────────────
    def _build_defaults_tab(self, nb: ttk.Notebook) -> None:
        f = ttk.Frame(nb)
        nb.add(f, text=t("advanced_settings.defaults"))
        tk.Label(f, text=t("adv.encoding_defaults"), font=(UI_FONT, 12, "bold")).pack(
            pady=px(20, 10)
        )

        opts = tk.LabelFrame(
            f, text=f"  {t('advanced_settings.default_encode_section')}  ", padx=px(20), pady=px(12)
        )
        opts.pack(fill="x", padx=px(20), pady=px(8))

        rows = [
            (t("settings.default_crf_label"), "default_crf", "18", None),
            (
                t("settings.default_preset_label"),
                "default_preset",
                "fast",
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
                ],
            ),
            (
                t("settings.default_audio_label"),
                "default_audio_bitrate",
                "192k",
                ["96k", "128k", "192k", "256k", "320k"],
            ),
        ]

        self._settings_vars: dict[str, tk.StringVar] = {}
        for i, (label, key, default, choices) in enumerate(rows):
            var = tk.StringVar(value=self.settings.get(key, default))
            self._settings_vars[key] = var
            if choices:
                box = ttk.Combobox(
                    opts, textvariable=var, values=choices, state="readonly", width=16
                )
            else:
                box = tk.Entry(opts, textvariable=var, width=8, relief="flat")
            self.form_row(opts, i, label, box, label_width=24, pady=6)

        self.out_folder_var = tk.StringVar(value=self.settings.get("default_output_folder", ""))
        FolderRow(
            opts, t("adv.default_out_folder"), self.out_folder_var, width=40, label_width=24
        ).grid(row=len(rows), column=0, columnspan=3, sticky="w", pady=px(6))

        self.auto_open_var = tk.BooleanVar(value=self.settings.get("auto_open_output", False))
        tk.Checkbutton(opts, text=t("adv.auto_open_output"), variable=self.auto_open_var).grid(
            row=len(rows) + 1, column=0, columnspan=3, sticky="w", pady=px(4)
        )
        self.start_box = ChoiceBox(opts, START_CHOICES, settings.START_PAGE.get())
        self.form_row(
            opts,
            len(rows) + 2,
            t("settings.start_the_app_on"),
            self.start_box,
            label_width=24,
            pady=6,
        )

        self.make_render_btn(f, t("advanced_settings.save_settings"), self._save_settings).pack(
            pady=px(15)
        )
        self.save_lbl = tk.Label(f, text="", fg=CLR["green"])
        self.save_lbl.pack()

    def _save_settings(self) -> None:
        changes: dict[str, object] = {key: var.get() for key, var in self._settings_vars.items()}
        changes["default_output_folder"] = self.out_folder_var.get()
        changes["auto_open_output"] = self.auto_open_var.get()
        changes["start_page"] = self.start_box.value.value
        changes["ffmpeg_path_override"] = self.ffmpeg_path_var.get()
        override = changes["ffmpeg_path_override"].strip()
        if override and not os.path.isfile(override):
            self.save_lbl.config(
                text=t("advanced_settings.ffmpeg_not_found_at_override", override=override),
                fg=CLR["red"],
            )
            return
        self.settings.update(changes)
        if update(changes):
            self.save_lbl.config(text=t("advanced_settings.settings_saved"), fg=CLR["green"])
        else:
            self.save_lbl.config(text=t("advanced_settings.save_failed"), fg=CLR["red"])
