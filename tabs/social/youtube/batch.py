"""Video Downloader: the batch queue - many links, downloaded one after another."""

from __future__ import annotations

import logging
import os
import tkinter as tk
from collections.abc import Callable, Sequence
from functools import partial
from tkinter import messagebox, ttk

from core import proc as _proc
from core import tasks
from core import ytdlp as ytdlp_core
from core.errors import ProcessError
from core.i18n import t, t_or
from core.ops import youtube as yto
from core.scaling import px
from tabs.base_tab import CLR, MONO_FONT, UI_FONT
from tabs.kit.tktyped import linked_scrollbar
from tabs.social.youtube.download import DownloadPart

logger = logging.getLogger("crossfader.social.youtube")


class BatchPart(DownloadPart):
    """Video Downloader: the batch queue - many links, downloaded one after another."""

    def _build_batch_panel(self, root: tk.Frame) -> None:
        self._batch_frame = tk.LabelFrame(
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
        self._build_batch_urls()
        self._build_batch_queue()

    def _build_batch_urls(self) -> None:
        """The pasted list of links and the buttons that fill the queue."""
        # URL textarea
        url_area_f = tk.Frame(self._batch_frame, bg=CLR["bg"])
        url_area_f.pack(fill="x", pady=px(0, 6))
        tk.Label(
            url_area_f,
            text=t("youtube.paste_urls_one_per_line"),
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        ).pack(anchor="w")
        self._batch_text = tk.Text(
            url_area_f,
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
        self._batch_text.pack(fill="x")

        batch_ctrl_f = tk.Frame(self._batch_frame, bg=CLR["bg"])
        batch_ctrl_f.pack(fill="x", pady=px(4, 6))
        tk.Button(
            batch_ctrl_f,
            text=t("youtube.add_urls"),
            relief="flat",
            font=(UI_FONT, 9),
            cursor="hand2",
            bg=CLR["panel"],
            fg=CLR["fg"],
            activebackground=CLR["accent"],
            activeforeground="white",
            command=self._batch_add_urls,
        ).pack(side="left", padx=px(0, 6))
        tk.Button(
            batch_ctrl_f,
            text=t("btn.clear"),
            relief="flat",
            font=(UI_FONT, 9),
            cursor="hand2",
            bg=CLR["panel"],
            fg=CLR["fg"],
            activebackground=CLR["red"],
            activeforeground="white",
            command=self._batch_clear,
        ).pack(side="left")

    def _build_batch_queue(self) -> None:
        """The queue (title, link, status) and Download all / Stop."""
        # Queue treeview
        tree_f = tk.Frame(self._batch_frame, bg=CLR["bg"])
        tree_f.pack(fill="both", expand=True)
        cols = ("title", "url", "status")
        self._batch_tree = ttk.Treeview(tree_f, columns=cols, show="headings", height=5)
        for col, text, width in (
            ("title", t_or("youtube.col_title", "Title"), 220),
            ("url", t_or("youtube.col_link", "Link"), 280),
            ("status", t_or("youtube.col_status", "Status"), 120),
        ):
            self._batch_tree.heading(col, text=text)
            self._batch_tree.column(col, width=px(width))
        b_sb = linked_scrollbar(tree_f, self._batch_tree)
        self._batch_tree.pack(side="left", fill="both", expand=True)
        b_sb.pack(side="right", fill="y")

        batch_act_f = tk.Frame(self._batch_frame, bg=CLR["bg"])
        batch_act_f.pack(fill="x", pady=px(6, 0))
        self._btn_dl_all = tk.Button(
            batch_act_f,
            text=t("youtube.download_all"),
            relief="flat",
            font=(UI_FONT, 10, "bold"),
            cursor="hand2",
            bg=CLR["green"],
            fg="white",
            activebackground=CLR["accent"],
            activeforeground="white",
            command=self._batch_download_all,
        )
        self._btn_dl_all.pack(side="left", padx=px(0, 8))
        self._btn_stop_batch = tk.Button(
            batch_act_f,
            text=t("youtube.stop_batch"),
            relief="flat",
            font=(UI_FONT, 10),
            cursor="hand2",
            bg=CLR["red"],
            fg="white",
            activebackground=CLR["pink"],
            activeforeground="white",
            state="disabled",
            command=self._batch_stop,
        )
        self._btn_stop_batch.pack(side="left")

    def _toggle_batch(self) -> None:
        self._batch_visible = not self._batch_visible
        if self._batch_visible:
            self._batch_frame.pack(fill="x", padx=px(20), pady=px(0, 8))
        else:
            self._batch_frame.pack_forget()

    def _batch_add_urls(self) -> None:
        raw = self._batch_text.get("1.0", tk.END).strip()
        urls = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        for url in urls:
            self._batch_tree.insert("", tk.END, values=("-", url, "Queued"))
        self._batch_text.delete("1.0", tk.END)

    def _batch_clear(self) -> None:
        for item in self._batch_tree.get_children():
            self._batch_tree.delete(item)

    def _batch_download_all(self) -> None:
        items = self._batch_tree.get_children()
        if not items:
            messagebox.showwarning(t("common.warning"), t("youtube.add_urls_to_the_queue_first"))
            return
        ytdlp = ytdlp_core.ytdlp_path()
        if not ytdlp:
            messagebox.showerror(t("common.error"), t("youtube.install_yt_dlp_first"))
            return
        self._batch_running = True
        self._cancel_requested = False
        self._btn_dl_all.config(state="disabled")
        self._btn_stop_batch.config(state="normal")
        tasks.submit(partial(self._batch_worker, items, ytdlp, self._batch_argv(ytdlp)))

    def _batch_argv(self, ytdlp: str) -> Callable[[str], list[str]]:
        """The download command for a queued link, as "Save as" says now:
        a video in its container, or sound only."""
        if self._audio_wanted():
            fmt = self._save_as_code()
            quality = self._audio_quality_var.get().split()[0]
            thumb, meta = self._embed_thumb_var.get(), self._add_metadata_var.get()
            return lambda url: yto.audio_argv(
                ytdlp, url, fmt, quality, playlist=True, thumbnail=thumb, metadata=meta
            )
        container = self._save_as_code()
        return lambda url: yto.download_argv(ytdlp, url, yto.SHARE, container, playlist=True)

    def _batch_row(self, item: str, title: str, status: str) -> None:
        """Show *title* and *status* in batch row *item* (its link stays)."""
        url = self._batch_tree.item(item, "values")[1]
        self._batch_tree.item(item, values=(title, url, status))

    def _batch_status(self, item: str, status: str) -> None:
        """Set the status column of a batch row (its URL and title stay)."""
        url, title = self._batch_tree.item(item, "values")[:2]
        self._batch_tree.item(item, values=(url, title, status))

    def _batch_worker(
        self, items: Sequence[str], ytdlp: str, argv: Callable[[str], list[str]]
    ) -> None:
        for item in items:
            if not self._batch_running:
                break
            vals = self._batch_tree.item(item, "values")
            url = vals[1] if vals else ""
            if not url:
                continue

            self.after(0, self._batch_status, item, "Fetching…")

            # Quick title fetch
            title = "-"
            try:
                from core import network as _net

                r = _proc.run(
                    yto.title_argv(ytdlp, url),
                    timeout=20,
                    env=_net.subprocess_env(url=url),
                )
                if r.returncode == 0:
                    title = r.stdout.strip().splitlines()[0][:60]
            except (ProcessError, OSError, ValueError):
                logger.debug("_batch_worker: best-effort step failed", exc_info=True)

            self.after(
                0,
                partial(self._batch_row, item, title, "Downloading…"),
            )

            dl_dir = os.path.join(os.path.expanduser("~"), "Downloads")
            out_path = os.path.join(dl_dir, "%(title)s.%(ext)s")

            try:
                cmd = argv(url)
            except OSError as exc:
                from core import network as _net

                self.after(
                    0, partial(self.log_tagged, self.console, _net.explain_error(exc), "error")
                )
                break
            cmd += self._build_common_ytdlp_args()
            cmd += yto.output_args(out_path, url)

            rc = self._run_ytdlp_sync_batch(cmd, url=url)
            status = "✔ Done" if rc == 0 else f"✘ Error ({rc})"

            self.after(
                0,
                partial(self._batch_row, item, title, status),
            )
            if rc == 0:
                self._append_history(title, "-", url, dl_dir)

        self.after(0, self._batch_finished)

    def _run_ytdlp_sync_batch(self, cmd: list[str], url: str = "https://www.youtube.com/") -> int:
        return self._run_with_fresh_circuits(cmd, url, batch=True)

    def _batch_stop(self) -> None:
        self._batch_running = False
        proc = self._active_proc
        if proc:
            try:
                self._kill_process_tree(proc)
            except OSError:
                logger.debug("_batch_stop: best-effort step failed", exc_info=True)
        self.log_tagged(self.console, t("youtube.batch_stopped"), "warn")

    def _batch_finished(self) -> None:
        self._batch_running = False
        self._btn_dl_all.config(state="normal")
        self._btn_stop_batch.config(state="disabled")
        self._progress["value"] = 0
        self._prog_status_var.set("Batch complete.")
        self.log_tagged(self.console, t("youtube.batch_download_finished"), "success")
