"""Video Downloader: the settings notebook's own pages - re-encoding, sound only,
subtitles and metadata, SponsorBlock, and the network options.  Each builds its
page, owns its settings and hands back a plain core.ops.youtube value."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any

from core.i18n import t, t_or
from core.ops import youtube as yto
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT, form_row
from tabs.kit.tktyped import on_write, set_enabled
from tabs.kit.widgets import ChoiceBox
from tabs.social.youtube.shared import X264_PRESETS, labeled_entry


def tick(parent: tk.Misc, text: str, var: tk.BooleanVar) -> tk.Checkbutton:
    """A checkbox in the downloader's look (not yet placed)."""
    return tk.Checkbutton(
        parent,
        text=text,
        variable=var,
        font=(UI_FONT, 9),
        bg=CLR["bg"],
        fg=CLR["fg"],
        activebackground=CLR["bg"],
        selectcolor=CLR["panel"],
    )


def pick(parent: tk.Misc, var: tk.StringVar, values: list[str], width: int) -> ttk.Combobox:
    """A read-only drop-down (not yet placed)."""
    return ttk.Combobox(
        parent, textvariable=var, values=values, state="readonly", width=width, font=(UI_FONT, 9)
    )


class EncodePage:
    """Re-encoding after the download: codecs, container, preset, size, quality
    (CRF) and the sound's bitrate and sample rate."""

    def __init__(self, page: tk.Misc) -> None:
        left = tk.Frame(page, bg=CLR["bg"])
        left.pack(side="left", fill="both", expand=True, padx=px(0, 16))
        right = tk.Frame(page, bg=CLR["bg"])
        right.pack(side="left", fill="both", expand=True)
        self._build_video(left)
        self._build_quality(right)

    def _build_video(self, col: tk.Frame) -> None:
        self.vcodec = tk.StringVar(value="libx264")
        self.acodec = tk.StringVar(value="aac")
        self.container = tk.StringVar(value="mp4")
        self.preset = tk.StringVar(value="fast")
        audio = ["aac", "libmp3lame", "flac", "libopus", "libvorbis", "copy"]
        for r, (label, var, values, width) in enumerate(
            (
                (t_or("youtube.video_codec", "Video codec:"), self.vcodec, yto.VIDEO_CODECS, 22),
                (t_or("youtube.audio_codec", "Audio codec:"), self.acodec, audio, 22),
                (
                    t_or("youtube.container", "Container:"),
                    self.container,
                    ["mp4", "mkv", "webm", "mov"],
                    12,
                ),
                (t_or("youtube.preset", "Preset:"), self.preset, X264_PRESETS, 14),
            )
        ):
            form_row(col, r, label, pick(col, var, values, width), label_width=18)
        sizes = {r: r.value.replace("x", "×") for r in yto.Resolution}
        sizes |= {
            yto.Resolution.ORIGINAL: t_or("youtube.original", "Original"),
            yto.Resolution.CUSTOM: t("smart_reframe.custom"),
        }
        self.res = ChoiceBox(
            col, sizes, yto.Resolution.ORIGINAL, width=14, on_change=self._show_custom
        )
        self.res.configure(font=(UI_FONT, 9))
        form_row(col, 4, t("common.resolution"), self.res, label_width=18)
        self.custom_size = tk.StringVar(value="1280×720")
        self._custom_entry = tk.Entry(
            col,
            textvariable=self.custom_size,
            width=10,
            relief="flat",
            font=(UI_FONT, 9),
            bg=CLR["input_bg"],
            fg=CLR["input_fg"],
            insertbackground=CLR["accent"],
        )
        self._custom_label = form_row(
            col, 5, t("youtube.custom_size"), self._custom_entry, label_width=18
        )
        self._show_custom()

    def _show_custom(self, _e: object = None) -> None:
        """The size box only for a custom resolution."""
        for w in (self._custom_label, self._custom_entry):
            if self.res.value is yto.Resolution.CUSTOM:
                w.grid()
            else:
                w.grid_remove()

    def _build_quality(self, col: tk.Frame) -> None:
        self.crf = tk.IntVar(value=18)
        self._crf_typed = tk.StringVar(value="18")
        scale = tk.Scale(
            col,
            variable=self.crf,
            from_=0,
            to=51,
            orient="horizontal",
            length=px(120),
            bg=CLR["panel"],
            fg=CLR["fg"],
            highlightthickness=0,
            command=lambda v: self._crf_typed.set(str(int(float(v)))),
        )
        entry = tk.Entry(
            col,
            textvariable=self._crf_typed,
            width=4,
            relief="flat",
            font=(UI_FONT, 9),
            bg=CLR["input_bg"],
            fg=CLR["input_fg"],
            insertbackground=CLR["accent"],
        )
        entry.bind("<Return>", self._crf_entered)
        form_row(col, 0, t("youtube.crf_0_51"), scale, entry, label_width=16)
        self.abitrate = tk.StringVar(value="192k")
        self.sample_rate = tk.StringVar(value="48000")
        rates = ["320k", "256k", "192k", "128k", "96k", "64k"]
        form_row(
            col, 1, t("batch_joiner.lbl_audio"), pick(col, self.abitrate, rates, 10), label_width=16
        )
        form_row(
            col,
            2,
            t("youtube.sample_rate"),
            pick(col, self.sample_rate, ["48000", "44100", "22050"], 10),
            label_width=16,
        )

    def _crf_entered(self, _e: object) -> None:
        self.crf.set(max(0, min(51, int(self._crf_typed.get() or 18))))

    def value(self) -> yto.Encode:
        return yto.Encode(
            vcodec=self.vcodec.get(),
            crf=int(self.crf.get()),
            preset=self.preset.get(),
            container=self.container.get(),
            resolution=self.res.value,
            custom_size=self.custom_size.get(),
            acodec=self.acodec.get(),
            abitrate=self.abitrate.get(),
            sample_rate=self.sample_rate.get(),
        )


class AudioPage:
    """Sound only: the format, yt-dlp's quality, the cover picture and tags."""

    def __init__(self, page: tk.Misc) -> None:
        r1 = tk.Frame(page, bg=CLR["bg"])
        r1.pack(fill="x", pady=px(4))
        tk.Label(
            r1, text=t("tts.audio_format_label"), font=(UI_FONT, 9), bg=CLR["bg"], fg=CLR["fg"]
        ).pack(side="left")
        self.format = tk.StringVar(value="mp3")
        pick(r1, self.format, ["mp3", "aac", "flac", "opus", "wav", "m4a"], 10).pack(
            side="left", padx=px(8)
        )
        r2 = tk.Frame(page, bg=CLR["bg"])
        r2.pack(fill="x", pady=px(4))
        tk.Label(
            r2, text=t("youtube.audio_quality"), font=(UI_FONT, 9), bg=CLR["bg"], fg=CLR["fg"]
        ).pack(side="left")
        self.quality = tk.StringVar(value=t("youtube.0_best"))
        qualities = [
            t("youtube.0_best"),
            "2",
            "4",
            t("youtube.5_medium"),
            "7",
            t("youtube.9_worst"),
        ]
        pick(r2, self.quality, qualities, 14).pack(side="left", padx=px(8))
        r3 = tk.Frame(page, bg=CLR["bg"])
        r3.pack(fill="x", pady=px(4))
        self.thumbnail = tk.BooleanVar(value=True)
        tick(r3, t("youtube.embed_thumbnail"), self.thumbnail).pack(side="left")
        self.metadata = tk.BooleanVar(value=True)
        tick(r3, t("youtube.add_metadata_tags"), self.metadata).pack(side="left", padx=px(16))

    def value(self) -> yto.Sound:
        return yto.Sound(
            format=self.format.get(),
            quality=self.quality.get().split()[0],
            thumbnail=self.thumbnail.get(),
            metadata=self.metadata.get(),
        )


class SubsPage:
    """Subtitles (language, format, embedded or burned in) and the metadata and
    chapters written into the file."""

    def __init__(self, page: tk.Misc) -> None:
        box = tk.Frame(page, bg=CLR["bg"])  # stays in place, so its rows can hide
        box.pack(fill="x")
        self.rows = tk.Frame(box, bg=CLR["bg"])
        self.rows.pack(fill="x")
        r1 = tk.Frame(self.rows, bg=CLR["bg"])
        r1.pack(fill="x", pady=px(4))
        self.download = tk.BooleanVar(value=False)
        tick(r1, t("youtube.download_subtitles"), self.download).pack(side="left")
        self._build_language()
        self._build_format()
        self._build_metadata(page)
        # language, format and embedding apply only with "Download subtitles" ticked
        self.detail_rows = [r for r in self.rows.winfo_children() if r is not r1]
        on_write(self.download, lambda: set_enabled(self.download.get(), *self.detail_rows))
        set_enabled(self.download.get(), *self.detail_rows)

    def _build_language(self) -> None:
        r2 = tk.Frame(self.rows, bg=CLR["bg"])
        r2.pack(fill="x", pady=px(4))
        tk.Label(
            r2, text=t("common.language"), font=(UI_FONT, 9), bg=CLR["bg"], fg=CLR["fgdim"]
        ).pack(side="left")
        self.lang = tk.StringVar(value="en")
        self.lang_cb = ttk.Combobox(
            r2,
            textvariable=self.lang,
            values=["en", "es", "fr", "de", "ja", "zh", "pt", "ar"],
            width=14,
            font=(UI_FONT, 9),
        )
        self.lang_cb.pack(side="left", padx=px(6))
        self.auto = tk.BooleanVar(value=False)
        tick(r2, t("youtube.include_auto_generated"), self.auto).pack(side="left", padx=px(10))

    def _build_format(self) -> None:
        """Subtitle file format, and embedding or burning them in."""
        r3 = tk.Frame(self.rows, bg=CLR["bg"])
        r3.pack(fill="x", pady=px(4))
        tk.Label(
            r3, text=t("common.format"), font=(UI_FONT, 9), bg=CLR["bg"], fg=CLR["fgdim"]
        ).pack(side="left")
        self.format = tk.StringVar(value="srt")
        pick(r3, self.format, ["srt", "vtt", "ass"], 8).pack(side="left", padx=px(6))
        r4 = tk.Frame(self.rows, bg=CLR["bg"])
        r4.pack(fill="x", pady=px(4))
        self.embed = tk.BooleanVar(value=False)
        tick(r4, t("youtube.embed_subtitles_in_container"), self.embed).pack(side="left")
        self.burn = tk.BooleanVar(value=False)
        self.burn_cb = tick(r4, t("youtube.burn_into_video_hardcode"), self.burn)
        self.burn_cb.pack(side="left", padx=px(16))

    def _build_metadata(self, page: tk.Misc) -> None:
        """Metadata and chapters written into the file."""
        tk.Frame(page, bg=CLR["border"], height=px(1)).pack(fill="x", pady=px(8))
        tk.Label(
            page,
            text=t("youtube.metadata_extra"),
            font=(UI_FONT, 9, "bold"),
            bg=CLR["bg"],
            fg=CLR["fg"],
        ).pack(anchor="w", pady=px(0, 4))
        meta_r = tk.Frame(page, bg=CLR["bg"])
        meta_r.pack(fill="x")
        self.chapters = tk.BooleanVar(value=True)
        tick(meta_r, t("youtube.embed_chapters"), self.chapters).pack(side="left")
        self.tags = tk.BooleanVar(value=True)
        tick(meta_r, t("youtube.embed_video_metadata"), self.tags).pack(side="left", padx=px(16))

    def show_languages(self, info: dict[str, Any]) -> None:
        """The languages a fetched video has subtitles in ("(auto) xx" for the
        automatic ones); English when it has its own."""
        manual: set[str] = set(info.get("subtitles") or {})
        auto: set[str] = set(info.get("automatic_captions") or {})
        labeled = [lang if lang in manual else f"(auto) {lang}" for lang in sorted(manual | auto)]
        if labeled:
            self.lang_cb["values"] = labeled
            self.lang.set("en" if "en" in manual else labeled[0])

    def value(self) -> yto.Subtitles | None:
        """The subtitles to download (None: not asked for)."""
        if not self.download.get():
            return None
        return yto.Subtitles(
            lang=self.lang.get().replace("(auto) ", ""),
            format=self.format.get(),
            auto=self.auto.get(),
            embed=self.embed.get(),
            burn=self.burn.get(),
        )


#: SponsorBlock's segment types (key, label) - the sponsor reads are skipped first
def _segments() -> list[tuple[str, str]]:
    return [
        ("sponsor", t_or("youtube.segment_sponsor", "Sponsor")),
        ("intro", t_or("youtube.segment_intro", "Intro")),
        ("outro", t_or("youtube.segment_outro", "Outro")),
        ("selfpromo", t_or("youtube.segment_selfpromo", "Self-promo")),
        ("interaction", t("youtube.interaction_reminder")),
        ("preview", t("youtube.preview_recap")),
        ("music_offtopic", t("youtube.non_music_section")),
    ]


class SponsorPage:
    """Which SponsorBlock segments to skip, and whether they're cut or marked."""

    def __init__(self, page: tk.Misc) -> None:
        tk.Label(
            page,
            text=t("youtube.skip_remove_these_segment_types"),
            font=(UI_FONT, 9, "bold"),
            bg=CLR["bg"],
            fg=CLR["fg"],
        ).pack(anchor="w", pady=px(0, 6))
        self.segments: dict[str, tk.BooleanVar] = {}
        grid = tk.Frame(page, bg=CLR["bg"])
        grid.pack(fill="x")
        for i, (key, label) in enumerate(_segments()):
            var = tk.BooleanVar(value=(key == "sponsor"))
            self.segments[key] = var
            tick(grid, label, var).grid(
                row=i // 4, column=i % 4, sticky="w", padx=px(8), pady=px(2)
            )
        row = tk.Frame(page, bg=CLR["bg"])
        row.pack(fill="x", pady=px(8, 0))
        tk.Label(
            row, text=t("youtube.action"), font=(UI_FONT, 9), bg=CLR["bg"], fg=CLR["fgdim"]
        ).pack(side="left")
        self.action = tk.StringVar(value="remove")
        for value, text, pad in (
            ("remove", t("youtube.remove_segments"), 8),
            ("mark", t("youtube.mark_as_chapters"), 4),
        ):
            tk.Radiobutton(
                row,
                text=text,
                variable=self.action,
                value=value,
                font=(UI_FONT, 9),
                bg=CLR["bg"],
                fg=CLR["fg"],
                activebackground=CLR["bg"],
                selectcolor=CLR["panel"],
            ).pack(side="left", padx=px(pad))


class NetworkPage:
    """The site login, rate limit, proxy, aria2c and the person's own yt-dlp arguments."""

    def __init__(self, page: tk.Misc) -> None:
        self.username = tk.StringVar()
        self.password = tk.StringVar()
        self.rate_limit = tk.StringVar()
        self.proxy = tk.StringVar()
        self.custom = tk.StringVar()
        labeled_entry(page, t("youtube.username"), self.username)
        labeled_entry(page, t("youtube.password"), self.password, show="*")
        labeled_entry(page, t("youtube.rate_limit"), self.rate_limit, width=14)
        self._hint(page, t("youtube.e_g_1m_500k_leave_blank_for_unlimited"))
        labeled_entry(page, t("youtube.proxy"), self.proxy, width=28)
        self._hint(page, t("youtube.e_g_socks5_127_0_0_1_1080"))
        tk.Frame(page, bg=CLR["border"], height=px(1)).pack(fill="x", pady=px(6))
        aria_row = tk.Frame(page, bg=CLR["bg"])
        aria_row.pack(fill="x", pady=px(3))
        self.aria2c = tk.BooleanVar(value=False)
        tick(
            aria_row, t("youtube.use_aria2c_fast_external_downloader_requires_ari"), self.aria2c
        ).pack(side="left", padx=px(4))
        labeled_entry(page, t("youtube.custom_yt_dlp_args"), self.custom, width=40)
        self._hint(page, t("youtube.e_g_write_comments_dateafter_now_7days"))

    @staticmethod
    def _hint(page: tk.Misc, text: str) -> None:
        tk.Label(page, text=text, font=(UI_FONT, 8), bg=CLR["bg"], fg=CLR["fgdim"]).pack(
            anchor="w", padx=px(20)
        )


def ytdlp_options(net: NetworkPage, subs: SubsPage, sponsor: SponsorPage) -> yto.Options:
    """The pages' yt-dlp options (after the app-wide network route: later wins)."""
    return yto.Options(
        username=net.username.get().strip(),
        password=net.password.get().strip(),
        rate_limit=net.rate_limit.get().strip(),
        proxy=net.proxy.get().strip(),
        aria2c=net.aria2c.get(),
        chapters=subs.chapters.get(),
        metadata=subs.tags.get(),
        sponsorblock=tuple(k for k, v in sponsor.segments.items() if v.get()),
        sponsorblock_mark=sponsor.action.get() == "mark",
        custom=net.custom.get().strip(),
    )
