"""Video Downloader: the settings notebook - quality, encoding, audio,
subtitles, SponsorBlock, sign-in and the time range."""

from __future__ import annotations

import logging
import tkinter as tk
from tkinter import ttk
from typing import Any

from core.i18n import t, t_or
from core.ops import youtube as yto
from core.scaling import px
from tabs.base_tab import CLR, MONO_FONT, UI_FONT
from tabs.kit.time_fields import RangePicker
from tabs.kit.tktyped import hide_tab, linked_scrollbar, on_write, set_enabled
from tabs.kit.widgets import ChoiceBox, fit_dropdown
from tabs.kit.youtube_login import LoginPanel
from tabs.social.youtube.batch import BatchPart
from tabs.social.youtube.shared import (
    FORMAT_FILTERS,
    SAVE_AS,
    X264_PRESETS,
    labeled_entry,
)

logger = logging.getLogger("crossfader.social.youtube")


class OptionsPart(BatchPart):
    """Video Downloader: the settings notebook - quality, encoding, audio,"""

    def _build_settings_notebook(self, root: tk.Frame) -> None:
        nb_frame = tk.Frame(root, bg=CLR["bg"])
        nb_frame.pack(fill="x", padx=px(20), pady=px(0, 8))

        style = ttk.Style()
        try:
            style.configure("YT.TNotebook", background=CLR["bg"])
            style.configure("YT.TNotebook.Tab", font=(UI_FONT, 9), padding=px(8, 4))
        except tk.TclError:
            logger.debug("_build_settings_notebook: best-effort step failed", exc_info=True)

        self._settings_nb = ttk.Notebook(nb_frame)
        self._settings_nb.pack(fill="x")

        # Tab 1: Quality
        self._tab_quality = tk.Frame(self._settings_nb, bg=CLR["bg"], padx=px(10), pady=px(8))
        self._settings_nb.add(self._tab_quality, text=t("youtube.quality"))
        self._build_quality_tab(self._tab_quality)

        # Tab 2: Encode
        self._tab_encode = tk.Frame(self._settings_nb, bg=CLR["bg"], padx=px(10), pady=px(8))
        self._settings_nb.add(self._tab_encode, text=t("youtube.encode"))
        self._build_encode_tab(self._tab_encode)

        # Tab 3: Audio Only
        self._tab_audio = tk.Frame(self._settings_nb, bg=CLR["bg"], padx=px(10), pady=px(8))
        self._settings_nb.add(self._tab_audio, text=t("youtube.audio_only"))
        self._build_audio_tab(self._tab_audio)

        # Tab 4: Subtitles & Meta (Upgraded)
        self._tab_subs = tk.Frame(self._settings_nb, bg=CLR["bg"], padx=px(10), pady=px(8))
        self._settings_nb.add(self._tab_subs, text=t("youtube.subs_meta"))
        self._build_subs_tab(self._tab_subs)

        # Tab 5: SponsorBlock
        self._tab_sponsor = tk.Frame(self._settings_nb, bg=CLR["bg"], padx=px(10), pady=px(8))
        self._settings_nb.add(self._tab_sponsor, text=t("youtube.sponsorblock"))
        self._build_sponsorblock_tab(self._tab_sponsor)

        # Tab 6: Auth / Network (Upgraded)
        self._tab_auth = tk.Frame(self._settings_nb, bg=CLR["bg"], padx=px(10), pady=px(8))
        self._settings_nb.add(self._tab_auth, text=t("youtube.network_advanced"))
        self._build_auth_tab(self._tab_auth)

        # Tab 7: PO tokens and the person's own login (saved; every yt-dlp run uses them)
        self._tab_login = tk.Frame(self._settings_nb, bg=CLR["bg"], padx=px(10), pady=px(8))
        self._settings_nb.add(
            self._tab_login, text=t_or("youtube.login.tab", "Sign-in & bot checks")
        )
        self._login = LoginPanel(self._tab_login)
        self._login.pack(fill="x")

        self._follow_choices()

    def _follow_choices(self) -> None:
        """Keep the pages in step with what is chosen."""
        # a format picked on the Encode or Audio page becomes "Save as" too
        on_write(self._container_var, lambda: self._picked_elsewhere(self._container_var.get()))
        on_write(self._audio_fmt_var, lambda: self._picked_elsewhere(self._audio_fmt_var.get()))
        on_write(self._dl_mode, self._show_mode_pages)
        self._show_mode_pages()
        self._show_quality_note()

    def _show_mode_pages(self) -> None:
        """Only what applies to the download mode shows: the Encode page when
        re-encoding, the Audio Only page for sound only, the subtitle options when
        there is a picture (burning them in only when re-encoding)."""
        mode = self._dl_mode.get()
        for page, wanted in (
            (self._tab_encode, mode == "encode"),
            (self._tab_audio, mode == "audio"),
        ):
            if wanted:
                self._settings_nb.add(page)  # a hidden page comes back in its place
            else:
                hide_tab(self._settings_nb, page)
        if mode == "audio":
            self._subs_rows.pack_forget()
        elif not self._subs_rows.winfo_manager():
            self._subs_rows.pack(fill="x")
        if mode != "encode":
            self._burn_subs_cb.pack_forget()
        elif not self._burn_subs_cb.winfo_manager():
            self._burn_subs_cb.pack(side="left", padx=px(16))

    def _build_save_as(self, parent: tk.Misc) -> None:
        # What to save: one choice for video or sound only (it is mirrored by
        # the Download Mode, the Encode page's container and the Audio page)
        save_row = tk.Frame(parent, bg=CLR["bg"])
        save_row.pack(fill="x", pady=px(0, 6))
        tk.Label(
            save_row,
            text=t("youtube.save_as"),
            font=(UI_FONT, 9, "bold"),
            bg=CLR["bg"],
            fg=CLR["fg"],
        ).pack(side="left")
        self._save_as_var = tk.StringVar(value=SAVE_AS["mp4"])
        save_cb = ttk.Combobox(
            save_row,
            textvariable=self._save_as_var,
            values=list(SAVE_AS.values()),
            state="readonly",
            width=32,
            font=(UI_FONT, 9),
        )
        save_cb.pack(side="left", padx=px(8))
        save_cb.bind("<<ComboboxSelected>>", lambda _e: self._set_save_as(self._save_as_code()))
        self._syncing = False

    def _build_quality_row(self, parent: tk.Misc) -> None:
        # Quality combobox + size estimate, and what the chosen row means
        q_row = tk.Frame(parent, bg=CLR["bg"])
        q_row.pack(fill="x")
        tk.Label(
            q_row, text=t("common.quality"), font=(UI_FONT, 9), bg=CLR["bg"], fg=CLR["fg"]
        ).pack(side="left")
        self._size_var = tk.StringVar(value="")
        tk.Label(
            q_row, textvariable=self._size_var, font=(UI_FONT, 9), bg=CLR["bg"], fg=CLR["orange"]
        ).pack(side="right")
        self._format_cb = ttk.Combobox(q_row, state="readonly", width=40, font=(UI_FONT, 9))
        self._format_cb["values"] = [t_or("youtube.fetch_info_first", "(fetch video info first)")]
        self._format_cb.current(0)
        self._format_cb.pack(side="left", padx=px(8), fill="x", expand=True)
        self._format_cb.bind("<<ComboboxSelected>>", self._on_format_selected)
        fit_dropdown(self._format_cb)
        self._quality_note = tk.Label(
            parent,
            text="",
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            justify="left",
            anchor="w",
            wraplength=px(640),
        )
        self._quality_note.pack(fill="x", pady=px(2, 6))

    def _build_quality_tab(self, parent: tk.Misc) -> None:
        self._build_save_as(parent)

        # Format filter radios
        filter_row = tk.Frame(parent, bg=CLR["bg"])
        filter_row.pack(fill="x", pady=px(0, 6))
        tk.Label(
            filter_row,
            text=t("youtube.filter"),
            font=(UI_FONT, 9, "bold"),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        ).pack(side="left")

        self._filter_var = tk.StringVar(value="all")
        for code, label in FORMAT_FILTERS.items():
            tk.Radiobutton(
                filter_row,
                text=label,
                variable=self._filter_var,
                value=code,
                font=(UI_FONT, 9),
                bg=CLR["bg"],
                fg=CLR["fg"],
                activebackground=CLR["bg"],
                selectcolor=CLR["panel"],
                command=self._filter_clicked,
            ).pack(side="left", padx=px(4))

        self._build_quality_row(parent)

        # Download mode radios
        mode_lf = tk.LabelFrame(
            parent,
            text=f"  {t('youtube.download_mode_section')}  ",
            font=(UI_FONT, 8, "bold"),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            bd=px(1),
            relief="solid",
            padx=px(10),
            pady=px(6),
        )
        mode_lf.pack(fill="x", pady=px(4, 0))

        self._dl_mode = tk.StringVar(value="copy")
        modes = [
            ("copy", t("youtube.direct_copy_remux_to_chosen_container_no_re_enco")),
            ("encode", t("youtube.re_encode_download_best_ffmpeg_with_encode_setti")),
            ("audio", t("youtube.audio_only_yt_dlp_x_with_chosen_audio_format_bit")),
        ]
        for val, label in modes:
            tk.Radiobutton(
                mode_lf,
                text=label,
                variable=self._dl_mode,
                value=val,
                font=(UI_FONT, 9),
                bg=CLR["bg"],
                fg=CLR["fg"],
                activebackground=CLR["bg"],
                selectcolor=CLR["panel"],
                command=self._mode_clicked,
            ).pack(anchor="w", pady=px(1))

    def _build_encode_tab(self, parent: tk.Misc) -> None:
        left = tk.Frame(parent, bg=CLR["bg"])
        left.pack(side="left", fill="both", expand=True, padx=px(0, 16))
        right = tk.Frame(parent, bg=CLR["bg"])
        right.pack(side="left", fill="both", expand=True)
        self._build_encode_video(left)
        self._build_encode_quality(right)

    @staticmethod
    def _encode_choice(
        parent: tk.Misc, var: tk.StringVar, values: list[str], width: int = 22
    ) -> ttk.Combobox:
        return ttk.Combobox(
            parent,
            textvariable=var,
            values=values,
            state="readonly",
            width=width,
            font=(UI_FONT, 9),
        )

    def _build_encode_video(self, col: tk.Frame) -> None:
        """Codecs, container, preset and size of the re-encode."""
        self._vcodec_var = tk.StringVar(value="libx264")
        self._acodec_var = tk.StringVar(value="aac")
        self._container_var = tk.StringVar(value="mp4")
        self._preset_var = tk.StringVar(value="fast")
        audio = ["aac", "libmp3lame", "flac", "libopus", "libvorbis", "copy"]
        for r, (label, var, values, width) in enumerate(
            (
                (
                    t_or("youtube.video_codec", "Video codec:"),
                    self._vcodec_var,
                    yto.VIDEO_CODECS,
                    22,
                ),
                (t_or("youtube.audio_codec", "Audio codec:"), self._acodec_var, audio, 22),
                (
                    t_or("youtube.container", "Container:"),
                    self._container_var,
                    ["mp4", "mkv", "webm", "mov"],
                    12,
                ),
                (t_or("youtube.preset", "Preset:"), self._preset_var, X264_PRESETS, 14),
            )
        ):
            self.form_row(
                col, r, label, self._encode_choice(col, var, values, width), label_width=18
            )
        sizes = {r: r.value.replace("x", "×") for r in yto.Resolution}
        sizes |= {
            yto.Resolution.ORIGINAL: t_or("youtube.original", "Original"),
            yto.Resolution.CUSTOM: t("smart_reframe.custom"),
        }
        self._res = ChoiceBox(
            col, sizes, yto.Resolution.ORIGINAL, width=14, on_change=self._show_custom_res
        )
        self._res.configure(font=(UI_FONT, 9))
        self.form_row(col, 4, t("common.resolution"), self._res, label_width=18)
        self._custom_res_var = tk.StringVar(value="1280×720")
        self._custom_res_entry = tk.Entry(
            col,
            textvariable=self._custom_res_var,
            width=10,
            relief="flat",
            font=(UI_FONT, 9),
            bg=CLR["input_bg"],
            fg=CLR["input_fg"],
            insertbackground=CLR["accent"],
        )
        self._custom_res_label = self.form_row(
            col, 5, t("youtube.custom_size"), self._custom_res_entry, label_width=18
        )
        self._show_custom_res()

    def _show_custom_res(self, _e: object = None) -> None:
        """The size box only for a custom resolution."""
        for w in (self._custom_res_label, self._custom_res_entry):
            if self._res.value is yto.Resolution.CUSTOM:
                w.grid()
            else:
                w.grid_remove()

    def _build_encode_quality(self, col: tk.Frame) -> None:
        """Quality (CRF) and the sound's bitrate and sample rate."""
        self._crf_var = tk.IntVar(value=18)
        self._crf_entry_var = tk.StringVar(value="18")
        crf_scale = tk.Scale(
            col,
            variable=self._crf_var,
            from_=0,
            to=51,
            orient="horizontal",
            length=px(120),
            bg=CLR["panel"],
            fg=CLR["fg"],
            highlightthickness=0,
            command=lambda v: self._crf_entry_var.set(str(int(float(v)))),
        )
        crf_entry = tk.Entry(
            col,
            textvariable=self._crf_entry_var,
            width=4,
            relief="flat",
            font=(UI_FONT, 9),
            bg=CLR["input_bg"],
            fg=CLR["input_fg"],
            insertbackground=CLR["accent"],
        )
        crf_entry.bind(
            "<Return>",
            lambda e: self._crf_var.set(max(0, min(51, int(self._crf_entry_var.get() or 18)))),
        )
        self.form_row(col, 0, t("youtube.crf_0_51"), crf_scale, crf_entry, label_width=16)
        self._abitrate_var = tk.StringVar(value="192k")
        self._asamplerate_var = tk.StringVar(value="48000")
        rates = ["320k", "256k", "192k", "128k", "96k", "64k"]
        self.form_row(
            col,
            1,
            t("batch_joiner.lbl_audio"),
            self._encode_choice(col, self._abitrate_var, rates, 10),
            label_width=16,
        )
        self.form_row(
            col,
            2,
            t("youtube.sample_rate"),
            self._encode_choice(col, self._asamplerate_var, ["48000", "44100", "22050"], 10),
            label_width=16,
        )

    def _build_audio_tab(self, parent: tk.Misc) -> None:
        r1 = tk.Frame(parent, bg=CLR["bg"])
        r1.pack(fill="x", pady=px(4))
        tk.Label(
            r1, text=t("tts.audio_format_label"), font=(UI_FONT, 9), bg=CLR["bg"], fg=CLR["fg"]
        ).pack(side="left")
        self._audio_fmt_var = tk.StringVar(value="mp3")
        ttk.Combobox(
            r1,
            textvariable=self._audio_fmt_var,
            values=["mp3", "aac", "flac", "opus", "wav", "m4a"],
            state="readonly",
            width=10,
            font=(UI_FONT, 9),
        ).pack(side="left", padx=px(8))

        r2 = tk.Frame(parent, bg=CLR["bg"])
        r2.pack(fill="x", pady=px(4))
        tk.Label(
            r2, text=t("youtube.audio_quality"), font=(UI_FONT, 9), bg=CLR["bg"], fg=CLR["fg"]
        ).pack(side="left")
        self._audio_quality_var = tk.StringVar(value=t("youtube.0_best"))
        ttk.Combobox(
            r2,
            textvariable=self._audio_quality_var,
            values=[
                t("youtube.0_best"),
                "2",
                "4",
                t("youtube.5_medium"),
                "7",
                t("youtube.9_worst"),
            ],
            state="readonly",
            width=14,
            font=(UI_FONT, 9),
        ).pack(side="left", padx=px(8))

        r3 = tk.Frame(parent, bg=CLR["bg"])
        r3.pack(fill="x", pady=px(4))
        self._embed_thumb_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            r3,
            text=t("youtube.embed_thumbnail"),
            variable=self._embed_thumb_var,
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fg"],
            activebackground=CLR["bg"],
            selectcolor=CLR["panel"],
        ).pack(side="left")
        self._add_metadata_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            r3,
            text=t("youtube.add_metadata_tags"),
            variable=self._add_metadata_var,
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fg"],
            activebackground=CLR["bg"],
            selectcolor=CLR["panel"],
        ).pack(side="left", padx=px(16))

    def _build_subs_tab(self, parent: tk.Misc) -> None:
        # Subtitles (a box that stays in place, so its rows can hide for sound only)
        box = tk.Frame(parent, bg=CLR["bg"])
        box.pack(fill="x")
        self._subs_rows = tk.Frame(box, bg=CLR["bg"])
        self._subs_rows.pack(fill="x")
        r1 = tk.Frame(self._subs_rows, bg=CLR["bg"])
        r1.pack(fill="x", pady=px(4))
        self._dl_subs_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            r1,
            text=t("youtube.download_subtitles"),
            variable=self._dl_subs_var,
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fg"],
            activebackground=CLR["bg"],
            selectcolor=CLR["panel"],
        ).pack(side="left")

        r2 = tk.Frame(self._subs_rows, bg=CLR["bg"])
        r2.pack(fill="x", pady=px(4))
        tk.Label(
            r2, text=t("common.language"), font=(UI_FONT, 9), bg=CLR["bg"], fg=CLR["fgdim"]
        ).pack(side="left")
        self._sub_lang_var = tk.StringVar(value="en")
        self._sub_lang_cb = ttk.Combobox(
            r2,
            textvariable=self._sub_lang_var,
            values=["en", "es", "fr", "de", "ja", "zh", "pt", "ar"],
            width=14,
            font=(UI_FONT, 9),
        )
        self._sub_lang_cb.pack(side="left", padx=px(6))

        self._sub_auto_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            r2,
            text=t("youtube.include_auto_generated"),
            variable=self._sub_auto_var,
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fg"],
            activebackground=CLR["bg"],
            selectcolor=CLR["panel"],
        ).pack(side="left", padx=px(10))
        self._build_subs_format(self._subs_rows)
        self._build_metadata_options(parent)
        # language, format and embedding apply only with "Download subtitles" ticked
        self._sub_detail_rows = [r for r in self._subs_rows.winfo_children() if r is not r1]
        on_write(
            self._dl_subs_var,
            lambda: set_enabled(self._dl_subs_var.get(), *self._sub_detail_rows),
        )
        set_enabled(self._dl_subs_var.get(), *self._sub_detail_rows)

    def _build_subs_format(self, parent: tk.Misc) -> None:
        """Subtitle file format, and embedding or burning them in."""
        r3 = tk.Frame(parent, bg=CLR["bg"])
        r3.pack(fill="x", pady=px(4))
        tk.Label(
            r3, text=t("common.format"), font=(UI_FONT, 9), bg=CLR["bg"], fg=CLR["fgdim"]
        ).pack(side="left")
        self._sub_fmt_var = tk.StringVar(value="srt")
        ttk.Combobox(
            r3,
            textvariable=self._sub_fmt_var,
            values=["srt", "vtt", "ass"],
            state="readonly",
            width=8,
            font=(UI_FONT, 9),
        ).pack(side="left", padx=px(6))

        r4 = tk.Frame(parent, bg=CLR["bg"])
        r4.pack(fill="x", pady=px(4))
        self._embed_subs_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            r4,
            text=t("youtube.embed_subtitles_in_container"),
            variable=self._embed_subs_var,
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fg"],
            activebackground=CLR["bg"],
            selectcolor=CLR["panel"],
        ).pack(side="left")
        self._burn_subs_var = tk.BooleanVar(value=False)
        self._burn_subs_cb = tk.Checkbutton(
            r4,
            text=t("youtube.burn_into_video_hardcode"),
            variable=self._burn_subs_var,
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fg"],
            activebackground=CLR["bg"],
            selectcolor=CLR["panel"],
        )
        self._burn_subs_cb.pack(side="left", padx=px(16))

    def _build_metadata_options(self, parent: tk.Misc) -> None:
        """Metadata and chapters written into the file."""
        # Metadata & Chapters (Upgraded features)
        tk.Frame(parent, bg=CLR["border"], height=px(1)).pack(fill="x", pady=px(8))
        tk.Label(
            parent,
            text=t("youtube.metadata_extra"),
            font=(UI_FONT, 9, "bold"),
            bg=CLR["bg"],
            fg=CLR["fg"],
        ).pack(anchor="w", pady=px(0, 4))

        meta_r = tk.Frame(parent, bg=CLR["bg"])
        meta_r.pack(fill="x")
        self._embed_chapters_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            meta_r,
            text=t("youtube.embed_chapters"),
            variable=self._embed_chapters_var,
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fg"],
            activebackground=CLR["bg"],
            selectcolor=CLR["panel"],
        ).pack(side="left")

        self._embed_metadata_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            meta_r,
            text=t("youtube.embed_video_metadata"),
            variable=self._embed_metadata_var,
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fg"],
            activebackground=CLR["bg"],
            selectcolor=CLR["panel"],
        ).pack(side="left", padx=px(16))

    def _build_sponsorblock_tab(self, parent: tk.Misc) -> None:
        tk.Label(
            parent,
            text=t("youtube.skip_remove_these_segment_types"),
            font=(UI_FONT, 9, "bold"),
            bg=CLR["bg"],
            fg=CLR["fg"],
        ).pack(anchor="w", pady=px(0, 6))

        cats = [
            ("sponsor", t_or("youtube.segment_sponsor", "Sponsor")),
            ("intro", t_or("youtube.segment_intro", "Intro")),
            ("outro", t_or("youtube.segment_outro", "Outro")),
            ("selfpromo", t_or("youtube.segment_selfpromo", "Self-promo")),
            ("interaction", t("youtube.interaction_reminder")),
            ("preview", t("youtube.preview_recap")),
            ("music_offtopic", t("youtube.non_music_section")),
        ]
        self._sb_vars: dict[str, tk.BooleanVar] = {}
        grid = tk.Frame(parent, bg=CLR["bg"])
        grid.pack(fill="x")
        for i, (key, label) in enumerate(cats):
            var = tk.BooleanVar(value=(key == "sponsor"))
            self._sb_vars[key] = var
            tk.Checkbutton(
                grid,
                text=label,
                variable=var,
                font=(UI_FONT, 9),
                bg=CLR["bg"],
                fg=CLR["fg"],
                activebackground=CLR["bg"],
                selectcolor=CLR["panel"],
            ).grid(row=i // 4, column=i % 4, sticky="w", padx=px(8), pady=px(2))

        action_row = tk.Frame(parent, bg=CLR["bg"])
        action_row.pack(fill="x", pady=px(8, 0))
        tk.Label(
            action_row, text=t("youtube.action"), font=(UI_FONT, 9), bg=CLR["bg"], fg=CLR["fgdim"]
        ).pack(side="left")
        self._sb_action_var = tk.StringVar(value="remove")
        tk.Radiobutton(
            action_row,
            text=t("youtube.remove_segments"),
            variable=self._sb_action_var,
            value="remove",
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fg"],
            activebackground=CLR["bg"],
            selectcolor=CLR["panel"],
        ).pack(side="left", padx=px(8))
        tk.Radiobutton(
            action_row,
            text=t("youtube.mark_as_chapters"),
            variable=self._sb_action_var,
            value="mark",
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fg"],
            activebackground=CLR["bg"],
            selectcolor=CLR["panel"],
        ).pack(side="left", padx=px(4))

    def _build_auth_tab(self, parent: tk.Misc) -> None:

        self._username_var = tk.StringVar()
        self._password_var = tk.StringVar()
        self._ratelimit_var = tk.StringVar()
        self._proxy_var = tk.StringVar()
        self._custom_args_var = tk.StringVar()

        labeled_entry(parent, t("youtube.username"), self._username_var)
        labeled_entry(parent, t("youtube.password"), self._password_var, show="*")
        labeled_entry(parent, t("youtube.rate_limit"), self._ratelimit_var, width=14)
        tk.Label(
            parent,
            text=t("youtube.e_g_1m_500k_leave_blank_for_unlimited"),
            font=(UI_FONT, 8),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        ).pack(anchor="w", padx=px(20))
        labeled_entry(parent, t("youtube.proxy"), self._proxy_var, width=28)
        tk.Label(
            parent,
            text=t("youtube.e_g_socks5_127_0_0_1_1080"),
            font=(UI_FONT, 8),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        ).pack(anchor="w", padx=px(20))

        tk.Frame(parent, bg=CLR["border"], height=px(1)).pack(fill="x", pady=px(6))

        # Advanced: Aria2c & Custom arguments
        aria_row = tk.Frame(parent, bg=CLR["bg"])
        aria_row.pack(fill="x", pady=px(3))
        self._use_aria2c_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            aria_row,
            text=t("youtube.use_aria2c_fast_external_downloader_requires_ari"),
            variable=self._use_aria2c_var,
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fg"],
            activebackground=CLR["bg"],
            selectcolor=CLR["panel"],
        ).pack(side="left", padx=px(4))

        labeled_entry(parent, t("youtube.custom_yt_dlp_args"), self._custom_args_var, width=40)
        tk.Label(
            parent,
            text=t("youtube.e_g_write_comments_dateafter_now_7days"),
            font=(UI_FONT, 8),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        ).pack(anchor="w", padx=px(20))

    def _build_time_range(self, root: tk.Frame) -> None:
        trim_lf = tk.LabelFrame(
            root,
            text=t("youtube.time_range"),
            padx=px(10),
            pady=px(8),
            font=(UI_FONT, 9, "bold"),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            bd=px(1),
            relief="solid",
        )
        trim_lf.pack(fill="x", padx=px(20), pady=px(0, 8))

        left_f = tk.Frame(trim_lf, bg=CLR["bg"])
        left_f.pack(side="left", fill="both", expand=True)

        right_f = tk.Frame(trim_lf, bg=CLR["bg"])
        right_f.pack(side="right", fill="y", padx=px(16, 0))
        self._build_trim_controls(left_f)
        self._build_chapter_list(right_f)

    def _build_trim_controls(self, left_f: tk.Frame) -> None:
        """Download only a section: on/off and its start and end."""
        # Trim controls
        trim_row = tk.Frame(left_f, bg=CLR["bg"])
        trim_row.pack(fill="x")
        self._trim_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            trim_row,
            text=t("youtube.trim_section_only"),
            variable=self._trim_var,
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fg"],
            activebackground=CLR["bg"],
            selectcolor=CLR["panel"],
            command=self._on_trim_toggle,
        ).pack(side="left")

        tk.Label(
            trim_row, text=t("youtube.from"), font=(UI_FONT, 9), bg=CLR["bg"], fg=CLR["fg"]
        ).pack(side="left", padx=px(16, 0))
        self._section = RangePicker(
            trim_row, start="00:00:00", end="00:00:00", joiner=t("youtube.to")
        )
        self._section.pack(side="left", padx=px(4))
        self._start_var, self._end_var = self._section.start.var, self._section.end.var
        self._start_ent, self._end_ent = self._section.start.entry, self._section.end.entry
        for entry in (self._start_ent, self._end_ent):
            entry.config(state="disabled", font=(MONO_FONT, 9), width=10)

        tk.Label(
            trim_row, text=t("youtube.hh_mm_ss"), font=(UI_FONT, 8), bg=CLR["bg"], fg=CLR["fgdim"]
        ).pack(side="left", padx=px(4, 0))

    def _build_chapter_list(self, right_f: tk.Frame) -> None:
        """The video's chapters, to pick a section from."""
        # Chapters listbox
        tk.Label(
            right_f,
            text=t("youtube.chapters_click_to_set_trim_range"),
            font=(UI_FONT, 8),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        ).pack(anchor="w")
        ch_box_f = tk.Frame(right_f, bg=CLR["bg"])
        ch_box_f.pack(fill="both", expand=True)
        self._chapters_lb = tk.Listbox(
            ch_box_f,
            height=4,
            width=44,
            bg=CLR["input_bg"],
            fg=CLR["input_fg"],
            font=(MONO_FONT, 8),
            selectbackground=CLR["accent"],
            selectforeground="white",
            relief="flat",
            highlightthickness=px(1),
            highlightbackground=CLR["border"],
        )
        ch_sb = linked_scrollbar(ch_box_f, self._chapters_lb)
        self._chapters_lb.pack(side="left", fill="both", expand=True)
        ch_sb.pack(side="right", fill="y")
        self._chapters_lb.bind("<<ListboxSelect>>", self._on_chapter_select)
        self._chapters_data: list[dict[str, Any]] = []
