"""Video Downloader: the batch queue - many links, downloaded one after another."""

from __future__ import annotations

import logging
import os
import tkinter as tk
from collections.abc import Callable
from functools import partial
from tkinter import messagebox, ttk
from typing import Any

from core import proc as _proc
from core import tasks
from core import ytdlp as ytdlp_core
from core.errors import ProcessError
from core.i18n import t, t_or
from core.ops import youtube as yto
from core.scaling import px
from tabs.base_tab import CLR, MONO_FONT, UI_FONT
from tabs.kit.tktyped import linked_scrollbar
from tabs.social.youtube.runner import ProgressRow, Runner, Say

logger = logging.getLogger("crossfader.social.youtube")


def _button(parent: tk.Misc, text: str, command: Callable[[], object], **look: Any) -> tk.Button:
    return tk.Button(
        parent, text=text, relief="flat", cursor="hand2", command=command, **look
    )  # fmt: skip


class BatchQueue:
    """Paste links, queue them, download them all with the current "Save as"
    (*argv* makes each one's command; *remember* keeps each downloaded one in the
    history).  Hidden until Batch mode is pressed."""

    def __init__(
        self,
        root: tk.Misc,
        *,
        runner: Runner,
        progress: ProgressRow,
        say: Say,
        remember: Callable[[str, str, str, str], object],
        argv: Callable[[str], Callable[[str], list[str]]],
    ) -> None:
        self._root = root
        self._runner = runner
        self._progress = progress
        self._say = say
        self._remember = remember  # (title, duration, link, file): kept in the history
        self._argv = argv
        self.running = False
        self.visible = False
        self.frame = tk.LabelFrame(
            root,
            text=t("youtube.batch_queue"),
            padx=px(10),
            pady=px(8),
            font=(UI_FONT, 9, "bold"),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            bd=px(1),
            relief="solid",
        )
        self._build_links()
        self._build_queue()

    def _build_links(self) -> None:
        """The pasted list of links and the buttons that fill the queue."""
        area = tk.Frame(self.frame, bg=CLR["bg"])
        area.pack(fill="x", pady=px(0, 6))
        tk.Label(
            area,
            text=t("youtube.paste_urls_one_per_line"),
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        ).pack(anchor="w")
        self.text = tk.Text(
            area,
            height=4,
            width=70,
            bg=CLR["input_bg"],
            fg=CLR["input_fg"],
            font=(MONO_FONT, 9),
            relief="flat",
            insertbackground=CLR["accent"],
            highlightthickness=px(1),
            highlightbackground=CLR["border"],
        )
        self.text.pack(fill="x")
        row = tk.Frame(self.frame, bg=CLR["bg"])
        row.pack(fill="x", pady=px(4, 6))
        look: dict[str, Any] = {
            "font": (UI_FONT, 9),
            "bg": CLR["panel"],
            "fg": CLR["fg"],
            "activeforeground": "white",
        }
        _button(
            row, t("youtube.add_urls"), self.add_typed, activebackground=CLR["accent"], **look
        ).pack(side="left", padx=px(0, 6))
        _button(row, t("btn.clear"), self.clear, activebackground=CLR["red"], **look).pack(
            side="left"
        )

    def _build_queue(self) -> None:
        """The queue (title, link, status) and Download all / Stop."""
        frame = tk.Frame(self.frame, bg=CLR["bg"])
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(
            frame, columns=("title", "url", "status"), show="headings", height=5
        )
        for col, text, width in (
            ("title", t_or("youtube.col_title", "Title"), 220),
            ("url", t_or("youtube.col_link", "Link"), 280),
            ("status", t_or("youtube.col_status", "Status"), 120),
        ):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=px(width))
        sb = linked_scrollbar(frame, self.tree)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        row = tk.Frame(self.frame, bg=CLR["bg"])
        row.pack(fill="x", pady=px(6, 0))
        self.btn_all = _button(
            row, t("youtube.download_all"), self.download_all, font=(UI_FONT, 10, "bold"),
            bg=CLR["green"], fg="white", activebackground=CLR["accent"], activeforeground="white",
        )  # fmt: skip
        self.btn_all.pack(side="left", padx=px(0, 8))
        self.btn_stop = _button(
            row, t("youtube.stop_batch"), self.stop, font=(UI_FONT, 10), bg=CLR["red"],
            fg="white", activebackground=CLR["pink"], activeforeground="white", state="disabled",
        )  # fmt: skip
        self.btn_stop.pack(side="left")

    def toggle(self) -> None:
        self.visible = not self.visible
        if self.visible:
            self.frame.pack(fill="x", padx=px(20), pady=px(0, 8))
        else:
            self.frame.pack_forget()

    def queue(self, url: str) -> None:
        self.tree.insert("", tk.END, values=("-", url, "Queued"))

    def add_typed(self) -> None:
        raw = self.text.get("1.0", tk.END).strip()
        for url in [ln.strip() for ln in raw.splitlines() if ln.strip()]:
            self.queue(url)
        self.text.delete("1.0", tk.END)

    def clear(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)

    def download_all(self) -> None:
        items = self.tree.get_children()
        if not items:
            messagebox.showwarning(t("common.warning"), t("youtube.add_urls_to_the_queue_first"))
            return
        ytdlp = ytdlp_core.ytdlp_path()
        if not ytdlp:
            messagebox.showerror(t("common.error"), t("youtube.install_yt_dlp_first"))
            return
        try:
            argv = self._argv(ytdlp)
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc))
            return
        self.running = True
        self._runner.cancel_requested = False
        self.btn_all.config(state="disabled")
        self.btn_stop.config(state="normal")
        links = [(item, self._link(item)) for item in items]
        tasks.submit(partial(self._work, links, ytdlp, argv))

    def _link(self, item: str) -> str:
        values = self.tree.item(item, "values")
        return str(values[1]) if values else ""

    def _show(self, item: str, status: str, title: str | None = None) -> None:
        """*status* (and *title*) in row *item*; its link stays."""
        values = self.tree.item(item, "values")
        first = title if title is not None else values[0]
        self.tree.item(item, values=(first, values[1], status))

    def _work(
        self, links: list[tuple[str, str]], ytdlp: str, argv: Callable[[str], list[str]]
    ) -> None:
        """Worker thread: each queued link in turn."""
        later = self._runner.later
        folder = os.path.join(os.path.expanduser("~"), "Downloads")
        for item, url in links:
            if not self.running:
                break
            if not url:
                continue
            later(self._show, item, "Fetching…")
            title = _title_of(ytdlp, url)
            later(self._show, item, "Downloading…", title)
            try:
                cmd = argv(url)
            except OSError as exc:
                from core import network as _net

                self._say(_net.explain_error(exc), "error")
                break
            cmd += yto.output_args(os.path.join(folder, "%(title)s.%(ext)s"), url)
            rc = self._runner.run(cmd, url, batch=True)
            later(self._show, item, "✔ Done" if rc == 0 else f"✘ Error ({rc})", title)
            if rc == 0:
                later(self._remember, title, "-", url, folder)
        later(self._finished)

    def stop(self) -> None:
        self.running = False
        try:
            self._runner.stop()
        except OSError:
            logger.debug("stop: best-effort step failed", exc_info=True)
        self._say(t("youtube.batch_stopped"), "warn")

    def _finished(self) -> None:
        self.running = False
        self.btn_all.config(state="normal")
        self.btn_stop.config(state="disabled")
        self._progress.show(0, "Batch complete.")
        self._say(t("youtube.batch_download_finished"), "success")


def _title_of(ytdlp: str, url: str) -> str:
    """Worker thread: a queued link's title, quickly ("-" when it can't be had)."""
    from core import network as _net

    try:
        r = _proc.run(yto.title_argv(ytdlp, url), timeout=20, env=_net.subprocess_env(url=url))
        if r.returncode == 0:
            return r.stdout.strip().splitlines()[0][:60]
    except (ProcessError, OSError, ValueError, IndexError):
        logger.debug("_title_of: best-effort step failed", exc_info=True)
    return "-"
