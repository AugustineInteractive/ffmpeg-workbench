"""Video Downloader: the page's main layout - link row, video facts,
output, progress and the action buttons."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from core.i18n import t, t_or
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.social.youtube.options import OptionsPart
from tabs.widgets import SaveRow, scroll_body


class LayoutPart(OptionsPart):
    """Video Downloader: the page's main layout - link row, video facts,"""

    def _build_ui(self) -> None:
        # Tails: a clear warning while downloads bypass Tor (Settings → Network)
        self._route_banner = tk.Label(
            self,
            text=t("youtube.direct_connection_not_anonymous_downloads_are_by"),
            bg="#B71C1C",
            fg="white",
            font=(UI_FONT, 10, "bold"),
            pady=px(6),
        )
        self._poll_route_banner()
        root = scroll_body(self)

        # 1. Header
        self.make_header(
            root,
            t("tab.youtube_downloader"),
            t("youtube.tab_description"),
            icon="▶",
        )

        # 1b. Legal / third-party disclaimer (always visible)
        self._build_disclaimer(root)

        # 2. URL row
        self._build_url_row(root)

        # 3. Info panel
        self._build_info_panel(root)

        # 4. Settings notebook
        self._build_settings_notebook(root)

        # 5. Time range / chapters
        self._build_time_range(root)

        # 6. Output row
        self._build_output_row(root)

        # 7. Progress row
        self._build_progress_row(root)

        # 8. Action buttons
        self._build_action_buttons(root)

        # 9. Batch panel (hidden by default)
        self._build_batch_panel(root)

        # 10. Console
        self.console = self.make_console_block(
            root, height=5, bg=CLR["bg"], padx=px(20), pady=px(0, 6)
        )

        # 11. History panel
        self._build_history_panel(root)

    def _build_disclaimer(self, root: tk.Frame) -> None:
        """
        Always-visible legal notice. Distances FFmpeg Workbench from
        the third-party yt-dlp tool and the platforms it interacts with,
        and shifts compliance/copyright responsibility onto the user.

        Translated like the rest of the app, but each translation ends by
        saying the English text is the authoritative one: legal language can
        shift meaning when translated.
        """
        outer = tk.Frame(
            root,
            bg=CLR["bg"],
            highlightthickness=px(1),
            highlightbackground=CLR["orange"],
        )
        outer.pack(fill="x", padx=px(20), pady=px(10, 4))

        inner = tk.Frame(outer, bg=CLR["bg"])
        inner.pack(fill="x", padx=px(12), pady=px(8))

        tk.Label(
            inner,
            text=t("youtube.important_notice_third_party_tool_user_responsib"),
            font=(UI_FONT, 10, "bold"),
            bg=CLR["bg"],
            fg=CLR["orange"],
            anchor="w",
        ).pack(fill="x")

        body = t("youtube.disclaimer_body")
        tk.Label(
            inner,
            text=body,
            font=(UI_FONT, 8),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            anchor="w",
            justify="left",
            wraplength=px(900),
        ).pack(fill="x", pady=px(4, 0))

    def _build_url_row(self, root: tk.Frame) -> None:
        url_f = tk.Frame(root, bg=CLR["bg"])
        url_f.pack(fill="x", padx=px(20), pady=px(14, 8))

        tk.Label(
            url_f, text=t("youtube.url"), font=(UI_FONT, 10, "bold"), bg=CLR["bg"], fg=CLR["fg"]
        ).pack(side="left")

        self._url_var = tk.StringVar()
        self._url_entry = tk.Entry(
            url_f,
            textvariable=self._url_var,
            width=52,
            relief="flat",
            font=(UI_FONT, 10),
            bg=CLR["input_bg"],
            fg=CLR["input_fg"],
            insertbackground=CLR["accent"],
            highlightthickness=px(1),
            highlightbackground=CLR["border"],
            highlightcolor=CLR["accent"],
        )
        self._url_entry.pack(side="left", padx=px(8))
        self._url_entry.bind("<<Paste>>", self._on_paste)

        # Playlist Toggle
        self._playlist_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            url_f,
            text=t("youtube.playlist"),
            variable=self._playlist_var,
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            activebackground=CLR["bg"],
            selectcolor=CLR["panel"],
            cursor="hand2",
        ).pack(side="left", padx=px(0, 8))

        def _btn(text: str, cmd: Callable[[], object], bg: str | None = None) -> tk.Button:
            b = tk.Button(
                url_f,
                text=text,
                relief="flat",
                font=(UI_FONT, 9),
                cursor="hand2",
                bg=bg or CLR["panel"],
                fg=CLR["fg"] if not bg else "white",
                activebackground=CLR["accent"],
                activeforeground="white",
                padx=px(8),
                pady=px(3),
                command=cmd,
            )
            b.pack(side="left", padx=px(0, 5))
            return b

        self._btn_fetch = _btn(t("youtube.fetch_info"), self._on_fetch)
        self._btn_preview = _btn(t("youtube.preview"), self._preview, bg=CLR["accent"])
        _btn(t("youtube.browser"), self._open_browser)
        self._btn_record = tk.Button(
            url_f,
            text=t("youtube.record"),
            relief="flat",
            font=(UI_FONT, 9),
            cursor="hand2",
            bg=CLR["red"],
            fg="white",
            activebackground=CLR["pink"],
            activeforeground="white",
            padx=px(8),
            pady=px(3),
            state="disabled",
            command=self._start_record,
        )
        self._btn_record.pack(side="left", padx=px(0, 5))

    def _build_info_panel(self, root: tk.Frame) -> None:
        info_lf = tk.LabelFrame(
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
        info_lf.pack(fill="x", padx=px(20), pady=px(0, 8))

        self._thumb_canvas = tk.Canvas(
            info_lf,
            width=px(256),
            height=px(144),
            bg="#0A0A0A",
            highlightthickness=px(1),
            highlightbackground=CLR["border"],
        )
        self._thumb_canvas.pack(side="left", padx=px(0, 14))
        self._thumb_canvas.create_text(
            px(128), px(72), text="...", fill=CLR["fgdim"], font=(UI_FONT, 13)
        )
        self._build_video_facts(info_lf)

    def _build_video_facts(self, info_lf: tk.LabelFrame) -> None:
        """Title, duration, channel, views, the live badge and Save thumbnail."""
        meta_right = tk.Frame(info_lf, bg=CLR["bg"])
        meta_right.pack(side="left", fill="both", expand=True, anchor="n")

        self._title_var = tk.StringVar(value="-")
        self._dur_var = tk.StringVar(value="-")
        self._channel_var = tk.StringVar(value="-")
        self._views_var = tk.StringVar(value="-")
        self._live_var = tk.StringVar(value="")

        for lbl_text, var in [
            (t_or("youtube.title", "Title:"), self._title_var),
            (t_or("youtube.duration", "Duration:"), self._dur_var),
            (t_or("youtube.channel", "Channel:"), self._channel_var),
            (t_or("youtube.views", "Views:"), self._views_var),
        ]:
            row = tk.Frame(meta_right, bg=CLR["bg"])
            row.pack(fill="x", pady=px(2))
            tk.Label(
                row,
                text=lbl_text,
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

        live_row = tk.Frame(meta_right, bg=CLR["bg"])
        live_row.pack(fill="x", pady=px(2))
        self._live_badge = tk.Label(
            live_row,
            textvariable=self._live_var,
            font=(UI_FONT, 9, "bold"),
            bg=CLR["red"],
            fg="white",
            padx=px(6),
            pady=px(1),
        )

        thumb_btn = tk.Button(
            meta_right,
            text=t("youtube.save_thumbnail"),
            relief="flat",
            font=(UI_FONT, 9),
            cursor="hand2",
            bg=CLR["panel"],
            fg=CLR["fg"],
            activebackground=CLR["accent"],
            activeforeground="white",
            command=self._save_thumbnail,
        )
        thumb_btn.pack(anchor="w", pady=px(6, 0))

    def _build_output_row(self, root: tk.Frame) -> None:
        self._out_var = tk.StringVar()
        out_row = SaveRow(root, t("youtube.save_to"), self._out_var)
        out_row.pack(fill="x", padx=px(20), pady=px(0, 8))  # with its own "Open folder"

    def _build_progress_row(self, root: tk.Frame) -> None:
        prog_f = tk.Frame(root, bg=CLR["bg"])
        prog_f.pack(fill="x", padx=px(20), pady=px(0, 6))
        self._progress = ttk.Progressbar(
            prog_f, orient="horizontal", mode="determinate", length=px(100)
        )
        self._progress.pack(side="left", fill="x", expand=True, padx=px(0, 10))
        self._prog_status_var = tk.StringVar(value="")
        tk.Label(
            prog_f,
            textvariable=self._prog_status_var,
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["orange"],
            width=38,
            anchor="w",
        ).pack(side="left")

    def _build_action_buttons(self, root: tk.Frame) -> None:
        btn_f = tk.Frame(root, bg=CLR["bg"])
        btn_f.pack(pady=px(8))

        self._btn_dl = self.make_render_btn(btn_f, t("youtube.download"), self._download, width=20)
        self._btn_dl.pack(side="left", padx=px(6))

        self._btn_cancel = tk.Button(
            btn_f,
            text=t("youtube.cancel"),
            font=(UI_FONT, 10),
            bg=CLR["red"],
            fg="white",
            height=2,
            width=12,
            cursor="hand2",
            relief="flat",
            state="disabled",
            activebackground=CLR["pink"],
            activeforeground="white",
            command=self._cancel_download,
        )
        self._btn_cancel.pack(side="left", padx=px(6))

        self._btn_batch_toggle = tk.Button(
            btn_f,
            text=t("youtube.batch_mode"),
            font=(UI_FONT, 10),
            bg=CLR["panel"],
            fg=CLR["fg"],
            height=2,
            width=14,
            cursor="hand2",
            relief="flat",
            activebackground=CLR["accent"],
            activeforeground="white",
            command=self._toggle_batch,
        )
        self._btn_batch_toggle.pack(side="left", padx=px(6))
