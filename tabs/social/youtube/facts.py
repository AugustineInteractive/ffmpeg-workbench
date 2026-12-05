"""Video Downloader: the "Video info" box - the thumbnail, the video's title,
length, channel and views, the live badge, and Save thumbnail."""

from __future__ import annotations

import base64
import http.client
import logging
import os
import tkinter as tk
from collections.abc import Callable
from functools import partial
from tkinter import messagebox
from typing import Any

from core import proc as _proc
from core import tasks
from core.i18n import t, t_or
from core.ops import youtube as yto
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.kit import dialogs
from tabs.kit.tktyped import draw_image
from tabs.social.youtube.shared import fmt_dur

logger = logging.getLogger("crossfader.social.youtube")

#: (message, tag) into the page's log
Say = Callable[[str, str], object]


class VideoFacts:
    """What a fetched link is.  *say* writes to the page's log (from any thread)."""

    def __init__(self, root: tk.Misc, say: Say) -> None:
        self._say = say
        self.photo: tk.PhotoImage | None = None
        self._bytes = b""
        box = tk.LabelFrame(
            root,
            text=t("youtube.video_info"),
            padx=px(10),
            pady=px(8),
            font=(UI_FONT, 9, "bold"),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            bd=px(1),
            relief="solid",
        )
        box.pack(fill="x", padx=px(20), pady=px(0, 8))
        self.canvas = tk.Canvas(
            box,
            width=px(256),
            height=px(144),
            bg="#0A0A0A",
            highlightthickness=px(1),
            highlightbackground=CLR["border"],
        )
        self.canvas.pack(side="left", padx=px(0, 14))
        self.canvas.create_text(px(128), px(72), text="...", fill=CLR["fgdim"], font=(UI_FONT, 13))
        self._build_facts(box)

    def _build_facts(self, box: tk.LabelFrame) -> None:
        """Title, duration, channel, views, the live badge and Save thumbnail."""
        right = tk.Frame(box, bg=CLR["bg"])
        right.pack(side="left", fill="both", expand=True, anchor="n")
        self.title = tk.StringVar(value="-")
        self.duration = tk.StringVar(value="-")
        self.channel = tk.StringVar(value="-")
        self.views = tk.StringVar(value="-")
        self.live = tk.StringVar(value="")
        for text, var in [
            (t_or("youtube.title", "Title:"), self.title),
            (t_or("youtube.duration", "Duration:"), self.duration),
            (t_or("youtube.channel", "Channel:"), self.channel),
            (t_or("youtube.views", "Views:"), self.views),
        ]:
            row = tk.Frame(right, bg=CLR["bg"])
            row.pack(fill="x", pady=px(2))
            tk.Label(
                row,
                text=text,
                font=(UI_FONT, 9, "bold"),
                width=10,
                anchor="e",
                bg=CLR["bg"],
                fg=CLR["fgdim"],
            ).pack(side="left")
            tk.Label(
                row,
                textvariable=var,
                font=(UI_FONT, 9),
                wraplength=px(400),
                justify="left",
                anchor="w",
                bg=CLR["bg"],
                fg=CLR["fg"],
            ).pack(side="left", padx=px(6))
        live_row = tk.Frame(right, bg=CLR["bg"])
        live_row.pack(fill="x", pady=px(2))
        self.live_badge = tk.Label(
            live_row,
            textvariable=self.live,
            font=(UI_FONT, 9, "bold"),
            bg=CLR["red"],
            fg="white",
            padx=px(6),
            pady=px(1),
        )
        tk.Button(
            right,
            text=t("youtube.save_thumbnail"),
            relief="flat",
            font=(UI_FONT, 9),
            cursor="hand2",
            bg=CLR["panel"],
            fg=CLR["fg"],
            activebackground=CLR["accent"],
            activeforeground="white",
            command=self.save_thumbnail,
        ).pack(anchor="w", pady=px(6, 0))

    def show(self, info: dict[str, Any]) -> bool:
        """Show *info*'s facts (and start fetching its thumbnail); True for a live stream."""
        views = info.get("view_count")
        self.title.set(info.get("title") or "Unknown")
        self.duration.set(fmt_dur(info.get("duration") or 0))
        self.channel.set(info.get("uploader") or info.get("channel") or "-")
        self.views.set(f"{views:,}" if isinstance(views, int) else "-")
        is_live = bool(info.get("is_live"))
        if is_live:
            self.live.set("  ⏺ LIVE  ")
            self.live_badge.pack(side="left", padx=px(4))
        else:
            self.live.set("")
            self.live_badge.pack_forget()
        return is_live

    # ── The thumbnail ────────────────────────────────────────────────
    def load_thumbnail(self, thumb_url: str) -> None:
        """Worker thread: fetch the thumbnail (through the app's network settings)
        and let FFmpeg decode it - Tk shows PNG natively, so no Pillow needed."""
        from core import network as _net

        try:
            with _net.urlopen(thumb_url, timeout=12, headers={"User-Agent": "Mozilla/5.0"}) as resp:
                data = resp.read()
            self._bytes = data
            tw, th = px(256), px(144)  # the thumbnail box, in screen pixels
            res = _proc.run(yto.thumbnail_preview_cmd(tw, th), timeout=20, text=False, input=data)
            if res.returncode != 0 or not res.stdout:
                raise RuntimeError(
                    (res.stderr or b"").decode("utf-8", "replace").strip()[-80:] or "decode failed"
                )
            png = base64.b64encode(res.stdout).decode("ascii")
            self.canvas.after(
                0, lambda: self._set_picture(tk.PhotoImage(master=self.canvas, data=png))
            )
        except (OSError, ValueError, http.client.HTTPException, tk.TclError) as exc:
            logger.debug("load_thumbnail: best-effort step failed", exc_info=True)
            err = str(exc) or type(exc).__name__
            self.canvas.after(0, partial(self._set_message, f"Thumbnail failed:\n{err[:80]}"))
            self.canvas.after(0, partial(self._say, f"⚠ Thumbnail load error: {err}", "warn"))

    def fetch_thumbnail(self, thumb_url: str) -> None:
        tasks.submit(partial(self.load_thumbnail, thumb_url))

    def _set_picture(self, photo: tk.PhotoImage) -> None:
        self.photo = photo
        self.canvas.delete("all")
        draw_image(self.canvas, 0, 0, photo, anchor="nw")

    def _set_message(self, msg: str) -> None:
        """Render a short status message into the thumbnail canvas."""
        try:
            self.canvas.delete("all")
            self.canvas.create_text(
                px(128),
                px(72),
                text=msg,
                fill=CLR["fgdim"],
                font=(UI_FONT, 9),
                justify="center",
                width=px(240),
            )
        except tk.TclError:
            logger.debug("_set_message: best-effort step failed", exc_info=True)

    def save_thumbnail(self) -> None:
        if self.photo is None:
            messagebox.showwarning(t("common.warning"), t("youtube.fetch_video_info_first"))
            return
        p = dialogs.asksaveasfilename(
            defaultextension=".png", filetypes=[("PNG", "*.png"), ("JPEG", "*.jpg")]
        )
        if not p:
            return
        if not self._bytes:
            messagebox.showwarning(
                t("common.warning"), t("youtube.fetch_video_info_first"), parent=self.canvas
            )
            return
        res = _proc.run(yto.thumbnail_save_cmd(p), timeout=30, text=False, input=self._bytes)
        if res.returncode == 0 and os.path.isfile(p):
            self._say(t("youtube.thumbnail_saved_p", p=p), "success")
        else:
            messagebox.showerror(
                t("common.error"),
                "Could not save the thumbnail:\n"
                + (res.stderr or b"").decode("utf-8", "replace")[-300:],
                parent=self.canvas,
            )
