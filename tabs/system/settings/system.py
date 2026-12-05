"""Settings: the System and Developer pages - the computer's details and a console."""

from __future__ import annotations

import logging
import tkinter as tk
from functools import partial
from tkinter import scrolledtext, ttk

from core import ffmpeg as ff
from core import proc as _proc
from core import sysinfo, tasks
from core.i18n import (
    t,
)
from core.scaling import px
from tabs.base_tab import CLR, MONO_FONT, UI_FONT
from tabs.system.settings.appearance import AppearancePart

logger = logging.getLogger("crossfader.system.advanced_settings")


class SystemPart(AppearancePart):
    """Settings: the System and Developer pages - the computer's details and a console."""

    # ─── System Info ──────────────────────────────────────────────────────────
    def _build_system_tab(self, nb: ttk.Notebook) -> None:
        f = ttk.Frame(nb)
        nb.add(f, text=t("advanced_settings.system_info"))
        self.system_info_page = (nb, f)  # Help → System Info selects it by widget

        hdr2 = tk.Frame(f)
        hdr2.pack(fill="x", padx=px(20), pady=px(16, 4))
        tk.Label(hdr2, text=t("adv.sys_hardware"), font=(UI_FONT, 12, "bold")).pack(side="left")
        tk.Button(
            hdr2,
            text=t("advanced_settings.refresh"),
            bg=CLR["panel"],
            fg=CLR["fg"],
            command=lambda: self._load_sysinfo(info_area),
        ).pack(side="right")

        info_area = scrolledtext.ScrolledText(
            f,
            height=28,
            bg=CLR["console_bg"],
            fg="#00FF88",
            font=(MONO_FONT, 10),
            insertbackground="#00FF88",
        )
        info_area.pack(fill="both", expand=True, padx=px(20), pady=px(8))

        self._load_sysinfo(info_area)

    def _load_sysinfo(self, area: tk.Text) -> None:
        """Read the System Info report in the background, then show it in *area*."""
        tasks.submit(
            partial(sysinfo.report, str(tk.TkVersion)),
            on_done=partial(self._show_sysinfo, area),
            name="SystemInfo",
        )

    @staticmethod
    def _show_sysinfo(area: tk.Text, text: str) -> None:
        area.config(state="normal")
        area.delete("1.0", tk.END)
        area.insert(tk.END, text)
        area.config(state="disabled")

    # ─── Developer ────────────────────────────────────────────────────────────
    def _build_dev_tab(self, nb: ttk.Notebook) -> None:
        f = ttk.Frame(nb)
        nb.add(f, text=t("advanced_settings.developer"))

        tk.Label(
            f, text=t("advanced_settings.ffmpeg_command_runner"), font=(UI_FONT, 12, "bold")
        ).pack(pady=px(20, 10))
        tk.Label(
            f, text=t("advanced_settings.run_any_custom_ffmpeg_command"), fg=CLR["fgdim"]
        ).pack(anchor="w", padx=px(20))

        self.dev_cmd_var = tk.StringVar()
        cmd_entry = tk.Entry(f, textvariable=self.dev_cmd_var, font=(MONO_FONT, 10), width=100)
        cmd_entry.pack(fill="x", padx=px(20), pady=px(4))
        cmd_entry.bind("<Return>", lambda _: self._run_dev_cmd())

        btn_row = tk.Frame(f)
        btn_row.pack(anchor="w", padx=px(20), pady=px(4))
        tk.Button(
            btn_row,
            text=t("advanced_settings.run"),
            bg=CLR["green"],
            fg="white",
            command=self._run_dev_cmd,
        ).pack(side="left", padx=px(4))
        tk.Button(
            btn_row,
            text=t("advanced_settings.clear"),
            bg=CLR["panel"],
            fg=CLR["fg"],
            command=lambda: self.dev_console.delete("1.0", tk.END),
        ).pack(side="left", padx=px(4))
        tk.Button(
            btn_row,
            text=t("advanced_settings.paste_version"),
            command=lambda: self.dev_cmd_var.set(ff.example_cmd("version")),
            bg=CLR["panel"],
            fg=CLR["fg"],
        ).pack(side="left", padx=px(4))
        tk.Button(
            btn_row,
            text=t("advanced_settings.paste_codecs"),
            command=lambda: self.dev_cmd_var.set(ff.example_cmd("codecs")),
            bg=CLR["panel"],
            fg=CLR["fg"],
        ).pack(side="left", padx=px(4))

        tk.Label(f, text=t("encode_queue.output_label"), fg=CLR["fgdim"]).pack(
            anchor="w", padx=px(20), pady=px(8, 2)
        )
        self.dev_console = scrolledtext.ScrolledText(
            f, height=20, bg=CLR["console_bg"], fg="#00FF88", font=(MONO_FONT, 9)
        )
        self.dev_console.pack(fill="both", expand=True, padx=px(20), pady=px(4))

    def _dev_print(self, text: str) -> None:
        self.dev_console.insert(tk.END, text)
        self.dev_console.see(tk.END)

    def _run_dev_cmd(self) -> None:
        cmd_str = self.dev_cmd_var.get().strip()
        if not cmd_str:
            return
        self.dev_console.insert(tk.END, f"$ {cmd_str}\n")
        self.dev_console.see(tk.END)

        def _work() -> None:
            import shlex

            try:
                parts = shlex.split(cmd_str)
            except ValueError:
                logger.debug("_work: best-effort step failed", exc_info=True)
                parts = cmd_str.split()
            proc = _proc.spawn(parts, stdout=_proc.PIPE, stderr=_proc.STDOUT, text=True)
            for line in _proc.lines(proc):
                self.after(0, self._dev_print, line)
            self.after(
                0, lambda: self.dev_console.insert(tk.END, f"\n[Exited {proc.returncode}]\n")
            )

        tasks.submit(_work)

    def show_system_info(self) -> None:
        nb, page = getattr(self, "system_info_page", (None, None))
        if nb is not None:
            nb.select(page)
