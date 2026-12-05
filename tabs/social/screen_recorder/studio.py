"""Screen Recorder: the Studio tab - source, picture, colour, sound, hotkey, output and
auto-stop settings."""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk

from core import tasks
from core.i18n import t, t_or
from core.scaling import px
from tabs.base_tab import CLR, MONO_FONT, UI_FONT
from tabs.kit.tktyped import on_write, set_enabled
from tabs.kit.widgets import ChoiceBox
from tabs.social.screen_recorder.recording import RecordingPart
from tabs.social.screen_recorder.shared import (
    CODEC_LABELS,
    LOADING_DEVICES,
    RECORD_CODECS,
    Chroma,
    RecordCodec,
)
from tabs.widgets import FolderRow


class StudioPart(RecordingPart):
    """Screen Recorder: the Studio tab - source, picture, colour, sound, hotkey, output and"""

    # ─────────────────────────────────────────────────────────────────────────
    #  Pro Studio Tab
    # ─────────────────────────────────────────────────────────────────────────
    def _build_studio_tab(self) -> None:
        self._build_capture_source()
        self._build_video_settings()
        self._build_audio_devices()
        self._build_hotkey()
        self._build_output_path()
        self._build_auto_stop()
        self._build_start_button()
        self._grey_for_wayland()

    def _grey_for_wayland(self) -> None:
        """On Wayland the desktop's screen-sharing dialog picks the screen, window
        or area, and the recorder there always makes H.264 with AAC sound: the
        settings it can't use are greyed out."""
        from core import recorder

        tool = recorder.wayland_tool() if recorder.session() == "wayland" else None
        set_enabled(
            not tool,
            self.region_row,
            self.window_row,
            self.vcodec,
            self._crf_row,
            self.chroma,
            self._preset_cb,
            self._acodec_cb,
        )
        if tool and self._wayland_note is None:
            self._wayland_note = tk.Label(
                self._src_frame,
                text=t(
                    "screen_recorder.wayland_recording_with_tool_choose_the_screen",
                    tool=os.path.basename(tool),
                ),
                font=(UI_FONT, 8),
                bg=CLR["bg"],
                fg=CLR["fgdim"],
                justify="left",
                anchor="w",
                wraplength=px(560),
            )
            self._wayland_note.pack(fill="x", pady=px(6, 0))

    def _build_capture_source(self) -> None:
        # ── Capture source ────────────────────────────────────────────────────
        src_f = tk.LabelFrame(
            self.tab_studio,
            text=f" {t('screen_recorder.capture_source_section')} ",
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            font=(UI_FONT, 9),
            padx=px(10),
            pady=px(8),
        )
        src_f.pack(fill="x", pady=px(0, 8))
        self._src_frame = src_f
        self._wayland_note: tk.Label | None = None

        # Row 0: desktop vs window radio
        mode_row = tk.Frame(src_f, bg=CLR["bg"])
        mode_row.pack(fill="x")
        tk.Radiobutton(
            mode_row,
            text=t("screen_recorder.full_screen_region"),
            variable=self.capture_mode_var,
            value="desktop",
            bg=CLR["bg"],
            fg=CLR["fg"],
            selectcolor=CLR["panel"],
            command=self._on_mode_change,
        ).pack(side="left")
        tk.Radiobutton(
            mode_row,
            text=t("screen_recorder.specific_window"),
            variable=self.capture_mode_var,
            value="window",
            bg=CLR["bg"],
            fg=CLR["fg"],
            selectcolor=CLR["panel"],
            command=self._on_mode_change,
        ).pack(side="left", padx=px(20, 0))
        self._build_region_row(src_f)
        self._build_window_row(src_f)
        self._on_mode_change()  # set initial visibility

    def _build_region_row(self, src_f: tk.LabelFrame) -> None:
        """Desktop mode: the region to record."""
        # Row 1: Region selector (visible in desktop mode)
        self.region_row = tk.Frame(src_f, bg=CLR["bg"])
        self.region_row.pack(fill="x", pady=px(6, 0))
        tk.Button(
            self.region_row,
            text=t("screen_recorder.select_area"),
            font=(UI_FONT, 9, "bold"),
            bg=CLR["panel"],
            fg=CLR["accent"],
            cursor="hand2",
            command=self._pick_area,
        ).pack(side="left")
        self.lbl_region = tk.Label(
            self.region_row,
            text=t("screen_recorder.current_full_screen"),
            font=(MONO_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        )
        self.lbl_region.pack(side="left", padx=px(8))
        tk.Button(
            self.region_row,
            text=t("snapshot.reset"),
            font=(UI_FONT, 8),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            relief="flat",
            cursor="hand2",
            command=self._reset_area,
        ).pack(side="left")

    def _build_window_row(self, src_f: tk.LabelFrame) -> None:
        """Window mode: the window to record."""
        # Row 2: Window picker (visible in window mode)
        self.window_row = tk.Frame(src_f, bg=CLR["bg"])
        self.window_row.pack(fill="x", pady=px(6, 0))
        tk.Button(
            self.window_row,
            text=t("screen_recorder.click_a_window"),
            font=(UI_FONT, 9, "bold"),
            bg=CLR["panel"],
            fg=CLR["accent"],
            cursor="hand2",
            command=self._pick_window_studio,
        ).pack(side="left")
        tk.Label(
            self.window_row,
            text=t("screen_recorder.or_type_title"),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            font=(UI_FONT, 9),
        ).pack(side="left")
        self._win_entry = tk.Entry(
            self.window_row,
            textvariable=self.window_title_var,
            width=30,
            bg=CLR["panel"],
            fg=CLR["fg"],
            insertbackground=CLR["fg"],
        )
        self._win_entry.pack(side="left", padx=px(4))
        self.lbl_window = tk.Label(
            self.window_row, text="", font=(MONO_FONT, 8), bg=CLR["bg"], fg=CLR["green"]
        )
        self.lbl_window.pack(side="left", padx=px(4))

    def _build_video_settings(self) -> None:
        """Video Settings."""
        tk.Frame(self.tab_studio, bg=CLR["border"], height=px(1)).pack(fill="x", pady=px(6))
        vid_f = tk.LabelFrame(
            self.tab_studio,
            text=f" {t('screen_recorder.video_section')} ",
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            font=(UI_FONT, 9),
            padx=px(10),
            pady=px(8),
        )
        vid_f.pack(fill="x", pady=px(0, 6))

        self.vcodec = ChoiceBox(
            vid_f, {c: CODEC_LABELS[c] for c in RECORD_CODECS}, RecordCodec.AUTO, width=32
        )

        self.form_row(
            vid_f,
            0,
            t("common.codec"),
            self.vcodec,
            tk.Label(
                vid_f,
                text=t("screen_recorder.framerate"),
                bg=CLR["bg"],
                fg=CLR["fg"],
                width=10,
                anchor="e",
            ),
            ttk.Combobox(
                vid_f, textvariable=self.fps_var, width=8, values=["24", "30", "60", "120"]
            ),
            label_width=12,
            pady=4,
        )
        self._build_quality_row(vid_f)
        self._build_colour_options(vid_f)

    def _build_quality_row(self, vid_f: tk.LabelFrame) -> None:
        """Quality: the CRF slider and its value."""
        crf_row = tk.Frame(vid_f, bg=CLR["bg"])
        self._crf_row = crf_row
        self.form_row(vid_f, 1, t("codec.lbl_crf_quality"), crf_row, label_width=12, pady=4)
        tk.Scale(
            crf_row,
            variable=self.crf_var,
            from_=0,
            to=51,
            orient="horizontal",
            length=px(150),
            bg=CLR["bg"],
            fg=CLR["fg"],
            highlightthickness=0,
        ).pack(side="left")
        tk.Label(
            crf_row,
            text=t("screen_recorder.lower_better_18_lossless"),
            font=(UI_FONT, 8),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        ).pack(side="left", padx=px(5))

    def _build_colour_options(self, vid_f: tk.LabelFrame) -> None:
        """Chroma, pixel format and encoder preset."""
        self.chroma = ChoiceBox(
            vid_f,
            {
                Chroma.STANDARD: t_or("screen_recorder.chroma_standard", "yuv420p (Standard)"),
                Chroma.FULL: t_or(
                    "screen_recorder.chroma_full", "yuv444p (Full Color, large file)"
                ),
            },
            Chroma.STANDARD,
            width=32,
        )

        self._preset_cb = ttk.Combobox(
            vid_f,
            textvariable=self.preset_var,
            width=12,
            state="readonly",
            values=["ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow"],
        )
        self.form_row(
            vid_f,
            2,
            t("codec.lbl_pixel_format"),
            self.chroma,
            tk.Label(
                vid_f,
                text=t("screen_recorder.encoder_preset"),
                bg=CLR["bg"],
                fg=CLR["fg"],
                width=10,
                anchor="e",
            ),
            self._preset_cb,
            label_width=12,
            pady=4,
        )

    def _build_audio_devices(self) -> None:
        """Which microphones and system sound to record."""
        # ── Audio Devices (Dynamic) ────────────────────────────────────────────
        aud_f = tk.LabelFrame(
            self.tab_studio,
            text=f" {t('screen_recorder.audio_sources_section')} ",
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            font=(UI_FONT, 9),
            padx=px(10),
            pady=px(8),
        )
        aud_f.pack(fill="x", pady=px(0, 6))

        self.cb_audio1 = ttk.Combobox(
            aud_f, textvariable=self.audio_src1_var, width=28, state="readonly"
        )

        self.cb_audio2 = ttk.Combobox(
            aud_f, textvariable=self.audio_src2_var, width=28, state="readonly"
        )
        self.form_row(
            aud_f,
            0,
            t("screen_recorder.source_1"),
            self.cb_audio1,
            tk.Label(aud_f, text=t("screen_recorder.source_2"), bg=CLR["bg"], fg=CLR["fg"]),
            self.cb_audio2,
            pady=4,
        )

        self._acodec_cb = ttk.Combobox(
            aud_f,
            textvariable=self.acodec_var,
            width=10,
            state="readonly",
            values=["aac", "flac", "libopus", "pcm_s16le"],
        )
        self.form_row(
            aud_f,
            1,
            t("codec.lbl_audio"),
            self._acodec_cb,
            tk.Checkbutton(
                aud_f,
                text=t("screen_recorder.capture_mouse_cursor"),
                variable=self.cursor_var,
                bg=CLR["bg"],
                fg=CLR["fg"],
                selectcolor=CLR["panel"],
            ),
            pady=8,
        )

        self.form_row(
            aud_f,
            2,
            t("screen_recorder.container"),
            ttk.Combobox(
                aud_f,
                textvariable=self.container_var,
                width=10,
                state="readonly",
                values=[".mp4", ".mkv", ".mov"],
            ),
        )

        # Start the background scan for audio hardware
        self.cb_audio1.set(LOADING_DEVICES)
        tasks.submit(self._load_audio_devices)

    def _build_hotkey(self) -> None:
        """A global hotkey to start and stop."""

        hotkey_f = tk.LabelFrame(
            self.tab_studio,
            text=f" {t('screen_recorder.hotkey_section')} ",
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            font=(UI_FONT, 9),
            padx=px(10),
            pady=px(8),
        )
        hotkey_f.pack(fill="x", pady=px(0, 6))

        tk.Checkbutton(
            hotkey_f,
            text=t("screen_recorder.enable_global_start_stop_hotkey"),
            variable=self.hotkey_enabled_var,
            bg=CLR["bg"],
            fg=CLR["fg"],
            selectcolor=CLR["panel"],
            command=self._on_hotkey_toggle,
        ).pack(side="left")
        tk.Label(hotkey_f, text=t("screen_recorder.hotkey"), bg=CLR["bg"], fg=CLR["fg"]).pack(
            side="left", padx=px(20, 4)
        )
        ttk.Combobox(
            hotkey_f,
            textvariable=self.hotkey_var,
            width=10,
            state="readonly",
            values=["Alt+F9", "Alt+F10", "Ctrl+Alt+R"],
        ).pack(side="left")
        self.lbl_hotkey_status = tk.Label(
            hotkey_f,
            text=t("screen_recorder.inactive"),
            font=(UI_FONT, 8),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        )
        self.lbl_hotkey_status.pack(side="left", padx=px(8))

    def _build_output_path(self) -> None:
        """Where recordings are saved."""

        path_f = tk.LabelFrame(
            self.tab_studio,
            text=f" {t('screen_recorder.output_path_section')} ",
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            font=(UI_FONT, 9),
            padx=px(10),
            pady=px(8),
        )
        path_f.pack(fill="x", pady=px(0, 6))

        FolderRow(
            path_f,
            t("screen_recorder.folder"),
            self.out_folder_var,
            open_button=True,
            fallback=self.last_output,
        ).pack(fill="x")

        r1 = tk.Frame(path_f, bg=CLR["bg"])
        r1.pack(fill="x", pady=px(6, 0))
        tk.Label(
            r1, text=t("screen_recorder.filename"), bg=CLR["bg"], fg=CLR["fg"], width=10, anchor="e"
        ).pack(side="left")
        tk.Entry(
            r1,
            textvariable=self.out_template_var,
            width=38,
            bg=CLR["panel"],
            fg=CLR["fg"],
            insertbackground=CLR["fg"],
        ).pack(side="left", padx=px(4))
        tk.Label(
            r1,
            text=t("screen_recorder.tokens_date_time_counter"),
            font=(UI_FONT, 8),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        ).pack(side="left", padx=px(4))

    def _build_auto_stop(self) -> None:
        """Stop by itself after a set time."""

        timer_f = tk.LabelFrame(
            self.tab_studio,
            text=f" {t('screen_recorder.auto_stop_section')} ",
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            font=(UI_FONT, 9),
            padx=px(10),
            pady=px(8),
        )
        timer_f.pack(fill="x", pady=px(0, 8))

        autostop_box = tk.Checkbutton(
            timer_f,
            text=t("screen_recorder.auto_stop_recording_after"),
            variable=self.autostop_var,
            bg=CLR["bg"],
            fg=CLR["fg"],
            selectcolor=CLR["panel"],
        )
        autostop_box.pack(side="left")

        def _hms_entry(var: tk.StringVar, label: str) -> tk.Entry:
            tk.Label(timer_f, text=label, bg=CLR["bg"], fg=CLR["fgdim"], font=(UI_FONT, 9)).pack(
                side="left", padx=px(8, 2)
            )
            e = tk.Entry(
                timer_f,
                textvariable=var,
                width=3,
                bg=CLR["panel"],
                fg=CLR["fg"],
                insertbackground=CLR["fg"],
                justify="center",
            )
            e.pack(side="left")
            return e

        _hms_entry(self.autostop_hh_var, "HH:")
        _hms_entry(self.autostop_mm_var, "MM:")
        _hms_entry(self.autostop_ss_var, "SS")
        tk.Label(
            timer_f,
            text=t("screen_recorder.00_05_00_5_minutes"),
            font=(UI_FONT, 8),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        ).pack(side="left", padx=px(6))
        # the time applies only with "Auto-stop" ticked
        self._autostop_fields = [w for w in timer_f.winfo_children() if w is not autostop_box]
        on_write(
            self.autostop_var,
            lambda: set_enabled(self.autostop_var.get(), *self._autostop_fields),
        )
        set_enabled(self.autostop_var.get(), *self._autostop_fields)

    def _build_start_button(self) -> None:
        """Start button."""
        self.btn_start_pro = tk.Button(
            self.tab_studio,
            text=t("screen_recorder.start_studio_recording"),
            font=(UI_FONT, 12, "bold"),
            bg=CLR["red"],
            fg="white",
            cursor="hand2",
            command=self._start_pro,
        )
        self.btn_start_pro.pack(pady=px(10, 0))
