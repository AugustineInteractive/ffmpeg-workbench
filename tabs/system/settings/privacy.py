"""Settings: Tor and Tails - the system's own anonymity network."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox

from core.i18n import (
    t,
)
from core.scaling import px
from tabs.base_tab import CLR
from tabs.kit.tktyped import grab_when_shown
from tabs.system.settings.tools import ToolsPart


class PrivacyPart(ToolsPart):
    """Settings: Tor and Tails - the system's own anonymity network."""

    def _build_tor_system_section(self, body: tk.Frame, special: str) -> None:
        lf = tk.LabelFrame(
            body,
            text="  " + ("Tails" if special == "tails" else "Whonix") + "  ",
            padx=px(12),
            pady=px(8),
        )
        lf.pack(fill="x", padx=px(20), pady=px(6))
        if special == "whonix":
            tk.Label(
                lf,
                text=t("advanced_settings.whonix_s_gateway_already_sends_all_traffic"),
                wraplength=px(760),
                justify="left",
            ).pack(anchor="w")
            return
        tk.Label(
            lf,
            text=t("advanced_settings.tails_sends_everything_through_tor_and_some"),
            wraplength=px(760),
            justify="left",
        ).pack(anchor="w")
        self._tails_lbl = tk.Label(lf, text="", fg=CLR["fgdim"], wraplength=px(760), justify="left")
        self._tails_lbl.pack(anchor="w", pady=px(4))
        r = tk.Frame(lf)
        r.pack(anchor="w")
        self._tails_on_btn = tk.Button(
            r,
            text=t("advanced_settings.allow_direct_downloads_not_anonymous"),
            fg=CLR["red"],
            command=self._tails_enable,
        )
        self._tails_on_btn.pack(side="left")
        tk.Button(r, text=t("advanced_settings.turn_off"), command=self._tails_disable).pack(
            side="left", padx=px(6)
        )
        self._tails_refresh()

    def _tails_refresh(self) -> None:
        from core import tails

        if tails.direct_enabled():
            text, colour = "Direct downloads are ON for this session (not anonymous).", CLR["red"]
        else:
            issues = tails.problems()
            text = (
                "Available - needs your administration password."
                if not issues
                else "Not available right now:\n• " + "\n• ".join(issues)
            )
            colour = CLR["fgdim"]
        self._tails_lbl.config(text=text, fg=colour)

    def _tails_enable(self) -> None:
        from core import tails

        issues = tails.problems()
        if issues:
            messagebox.showinfo(t("advanced_settings.tails"), "\n\n".join(issues), parent=self)
            return
        if not messagebox.askyesno(
            t("advanced_settings.not_anonymous"),
            t("advanced_settings.downloads_will_connect_directly_not_through_tor"),
            icon="warning",
            default="no",
            parent=self,
        ):
            return
        dlg = tk.Toplevel(self)
        dlg.title("Administration password")
        dlg.transient(self.winfo_toplevel())
        tk.Label(
            dlg, text=t("advanced_settings.tails_administration_password_set_at_the_welcome")
        ).pack(padx=px(14), pady=px(12, 4))
        pw = tk.StringVar()
        entry = tk.Entry(dlg, textvariable=pw, show="•", width=30)
        entry.pack(padx=px(14))
        remember = tk.BooleanVar(value=False)
        tk.Checkbutton(
            dlg, text=t("advanced_settings.remember_it_until_i_close_the_app"), variable=remember
        ).pack(padx=px(14), pady=px(4))
        msg = tk.Label(dlg, text="", fg=CLR["red"])
        msg.pack()

        def ok(_e: object = None) -> None:
            done, text = tails.enable(pw.get(), remember.get())
            pw.set("")
            if done:
                dlg.destroy()
                self._tails_refresh()
                messagebox.showinfo(t("advanced_settings.tails"), text, parent=self)
            else:
                msg.config(text=text)

        bf = tk.Frame(dlg)
        bf.pack(pady=px(10))
        tk.Button(bf, text=t("advanced_settings.turn_on"), command=ok).pack(side="left", padx=px(4))

        def cancel() -> None:
            pw.set("")
            dlg.destroy()

        tk.Button(bf, text=t("btn.cancel"), command=cancel).pack(side="left", padx=px(4))
        entry.bind("<Return>", ok)
        entry.focus_set()
        grab_when_shown(dlg)

    def _tails_disable(self) -> None:
        from core import tails

        tails.disable()
        self._tails_refresh()
