"""
tabs/kit/youtube_login.py - the Video Downloader's "Sign-in & bot checks"
page: YouTube's PO tokens (core/bgutil.py) on or off, and the person's own
login, from their browser or a cookies.txt file.

What is set here is saved and used by every yt-dlp run in the app
(core/ytdlp.base_argv): fetching info, downloads, subtitles, the batch queue
and the command line.
"""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from core import bgutil, browsers, settings, tasks
from core.i18n import t, t_or
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.kit import dialogs
from tabs.kit.tktyped import on_write
from tabs.kit.widgets import fit_dropdown

#: the first line of a cookies.txt (Netscape format), as browsers' exporters write it
_COOKIE_HEADERS = ("# netscape http cookie file", "# http cookie file")


def is_cookies_file(path: str) -> bool:
    """*path* looks like a cookies.txt: the Netscape header, or lines of seven
    tab-separated fields."""
    if not path.lower().endswith(".txt") or not os.path.isfile(path):
        return False
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            head = [fh.readline() for _ in range(20)]
    except OSError:
        return False
    if head and head[0].strip().lower().startswith(_COOKIE_HEADERS):
        return True
    rows = [line for line in head if line.strip() and not line.startswith("#")]
    return bool(rows) and all(len(line.rstrip("\n").split("\t")) == 7 for line in rows)


class LoginPanel(tk.Frame):
    """PO tokens, and the person's own YouTube login (optional)."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, bg=CLR["bg"])
        self._found: list[browsers.Browser] = []
        self._args: dict[str, str] = {}  # shown name -> --cookies-from-browser value
        self._none = t_or("youtube.login.none", "Don't use")
        self._po_var = tk.BooleanVar(master=self, value=settings.YTDLP_PO_TOKENS.get())
        self._cookies_var = tk.StringVar(master=self, value=settings.YTDLP_COOKIES_FILE.get())
        self._browser_var = tk.StringVar(master=self, value=self._none)
        self._build_tokens()
        tk.Frame(self, bg=CLR["border"], height=px(1)).pack(fill="x", pady=px(8))
        self._build_login()
        self._note(
            t_or(
                "youtube.login.responsible",
                "Only download videos you own or have permission to save: see DISCLAIMER.md.",
            ),
            pady=(8, 0),
        )
        self._show_browsers([])
        self.find_browsers(announce=False)

    # ── building ─────────────────────────────────────────────────────────────

    def _note(self, text: str, pady: tuple[int, int] = (0, 0)) -> tk.Label:
        label = tk.Label(
            self,
            text=text,
            font=(UI_FONT, 8),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            justify="left",
            anchor="w",
            wraplength=px(620),
        )
        label.pack(fill="x", padx=px(4), pady=px(*pady))
        return label

    def _build_tokens(self) -> None:
        row = tk.Frame(self, bg=CLR["bg"])
        row.pack(fill="x")
        tk.Checkbutton(
            row,
            text=t_or(
                "youtube.login.po_tokens", "Answer YouTube's bot check automatically (PO tokens)"
            ),
            variable=self._po_var,
            command=self._po_changed,
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fg"],
            activebackground=CLR["bg"],
            selectcolor=CLR["panel"],
            cursor="hand2",
        ).pack(side="left")
        install = bgutil.locate()
        state = (
            f"bgutil {install.version}"
            if install is not None
            else t_or("youtube.login.no_bgutil", "bgutil isn't in this copy")
        )
        tk.Label(row, text=state, font=(UI_FONT, 8), bg=CLR["bg"], fg=CLR["fgdim"]).pack(
            side="right"
        )
        self._note(
            t_or(
                "youtube.login.po_hint",
                'Helps when YouTube says "Sign in to confirm you\'re not a bot". The tokens are '
                "made on this computer (bgutil, run by the bundled Deno); nothing is signed in.",
            )
        )

    def _button(self, parent: tk.Misc, text: str, command: Callable[[], object]) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            relief="flat",
            font=(UI_FONT, 9),
            cursor="hand2",
            bg=CLR["panel"],
            fg=CLR["fg"],
            activebackground=CLR["accent"],
            activeforeground="white",
            command=command,
        )

    def _build_login(self) -> None:
        tk.Label(
            self,
            text=t_or("youtube.login.title", "Your own YouTube login (optional)"),
            font=(UI_FONT, 9, "bold"),
            bg=CLR["bg"],
            fg=CLR["fg"],
        ).pack(anchor="w")
        row = tk.Frame(self, bg=CLR["bg"])
        row.pack(fill="x", pady=px(4, 2))
        tk.Label(
            row, text=t_or("youtube.login.browser", "Browser"), font=(UI_FONT, 9), width=12,
            anchor="e", bg=CLR["bg"], fg=CLR["fgdim"],
        ).pack(side="left")  # fmt: skip
        self._browser_cb = ttk.Combobox(
            row, textvariable=self._browser_var, state="readonly", width=34, font=(UI_FONT, 9)
        )
        self._browser_cb.pack(side="left", padx=px(6))
        self._browser_cb.bind("<<ComboboxSelected>>", lambda _e: self._browser_chosen())
        self._button(
            row, "🔍 " + t_or("youtube.login.find", "Find my browsers"), self.find_browsers
        ).pack(side="left")
        self._found_note = self._note("")
        self._build_cookies_row()
        self._note(
            t_or(
                "youtube.login.hint",
                "Sign in to YouTube in that browser first; yt-dlp reads its login each time it "
                "runs. Firefox works best: on Windows, Chrome, Edge and Brave lock their "
                "cookies. Or use a cookies.txt file (drop one on this page). YouTube may limit "
                "accounts used by download tools, so a spare account is safest. Your login "
                "is only sent to the sites you download from.",
            )
        )

    def _build_cookies_row(self) -> None:
        row = tk.Frame(self, bg=CLR["bg"])
        row.pack(fill="x", pady=px(2))
        tk.Label(
            row, text=t("youtube.cookies_txt"), font=(UI_FONT, 9), width=12, anchor="e",
            bg=CLR["bg"], fg=CLR["fgdim"],
        ).pack(side="left")  # fmt: skip
        tk.Entry(
            row,
            textvariable=self._cookies_var,
            width=36,
            relief="flat",
            font=(UI_FONT, 9),
            bg=CLR["input_bg"],
            fg=CLR["input_fg"],
            insertbackground=CLR["accent"],
            highlightthickness=px(1),
            highlightbackground=CLR["border"],
            highlightcolor=CLR["accent"],
        ).pack(side="left", padx=px(6))
        self._button(row, t("btn.browse"), self._browse).pack(side="left")
        on_write(self._cookies_var, self._cookies_changed)

    # ── what the person does ─────────────────────────────────────────────────

    def _po_changed(self) -> None:
        settings.YTDLP_PO_TOKENS.set(bool(self._po_var.get()))

    def _cookies_changed(self) -> None:
        settings.YTDLP_COOKIES_FILE.set(self._cookies_var.get().strip())

    def _browse(self) -> None:
        path = dialogs.askopenfilename(
            filetypes=[(t("youtube.text_cookies"), "*.txt"), (t("youtube.all_files"), "*")]
        )
        if path:
            self.use_cookies_file(path)

    def use_cookies_file(self, path: str) -> bool:
        """Use *path* as the login (a dropped or chosen cookies.txt); False
        when it isn't one."""
        if not is_cookies_file(path):
            return False
        self._cookies_var.set(path)
        self._browser_var.set(self._none)
        settings.YTDLP_COOKIES_BROWSER.set("")
        return True

    def _browser_chosen(self) -> None:
        settings.YTDLP_COOKIES_BROWSER.set(self._args.get(self._browser_var.get(), ""))

    def find_browsers(self, announce: bool = True) -> None:
        """Look for browsers (in the background: their folders can be large)."""
        if announce:
            self._found_note.configure(text=t_or("youtube.login.looking", "Looking…"))
        tasks.submit(
            browsers.find,
            on_done=lambda found: self._show_browsers(found, announce),
            name="find browsers",
        )

    def _show_browsers(self, found: list[browsers.Browser], announce: bool = False) -> None:
        self._found = found
        locked = t_or("youtube.login.locked", "{name} (may be locked)")
        self._args = {(locked.format(name=b.name) if b.locked else b.name): b.arg for b in found}
        saved = settings.YTDLP_COOKIES_BROWSER.get()
        if saved and saved not in self._args.values():  # saved, but not found now
            self._args[browsers.name_of(saved, found)] = saved
        self._browser_cb.configure(values=[self._none, *self._args])
        fit_dropdown(self._browser_cb)
        chosen = [name for name, arg in self._args.items() if arg == saved]
        self._browser_var.set(chosen[0] if chosen else self._none)
        if announce:
            self._found_note.configure(text=self._found_text(found))

    @staticmethod
    def _found_text(found: list[browsers.Browser]) -> str:
        if not found:
            return t_or("youtube.login.none_found", "No browser logins were found.")
        names = ", ".join(dict.fromkeys(b.name for b in found))
        return t_or("youtube.login.found", "Found: {names}").format(names=names)
