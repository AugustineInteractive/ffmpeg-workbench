"""Audio Converter: the page itself - made from its parts."""

from __future__ import annotations

import tkinter as tk

from core.i18n import t
from core.scaling import px
from tabs.audio.exporter.effects import EffectsPart
from tabs.base_tab import CLR, MONO_FONT
from tabs.widgets import open_folder_button, scroll_body


class AudioExporterTab(EffectsPart):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.file_path = ""
        self._build_ui()

    def _build_ui(self) -> None:
        # -- header --
        self.make_header(
            self, t("tab.audio_converter"), subtitle=t("exporter.subtitle"), icon="\U0001f4be"
        )  # floppy disk

        self._inner = scroll_body(self)

        self._build_source_section()
        self._build_source_info_section()
        self._build_format_section()
        self._build_quality_section()
        self._build_sample_section()
        self._build_trim_section()
        self._build_effects_section()
        self._build_size_section()
        self._build_metadata_section()
        self._build_output_section()
        self._build_console_section()

    def _build_source_section(self) -> None:
        sec = self.make_section(self._inner, title=t("exporter.section.source"))
        self.src_var = tk.StringVar()
        row = self.make_file_row(sec, t("exporter.input_file"), self.src_var, self._browse_src)
        row.pack(fill="x", pady=px(4))

    def _build_source_info_section(self) -> None:
        sec = self.make_section(self._inner, title=t("exporter.section.source_info"))
        self._info_lbl = tk.Label(
            sec,
            text=t("exporter.no_file_loaded_browse_to_open_a"),
            font=(MONO_FONT, 9),
            anchor="w",
            justify="left",
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        )
        self._info_lbl.pack(fill="x", padx=px(4), pady=px(2))

    def _build_output_section(self) -> None:
        sec = self.make_section(self._inner, title=t("exporter.section.output"))
        self.out_var = tk.StringVar()
        row = self.make_file_row(sec, t("exporter.save_as"), self.out_var, self._browse_out)
        row.pack(fill="x", pady=px(4))
        open_folder_button(row, self.out_var.get).pack(side="left", padx=px(6, 0))

        # Overwrite warning
        opts = tk.Frame(sec, bg=CLR["bg"])
        opts.pack(fill="x", pady=px(2))
        self.overwrite_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            opts,
            text=t("exporter.overwrite"),
            variable=self.overwrite_var,
            bg=CLR["bg"],
            fg=CLR["fg"],
            selectcolor=CLR["input_bg"],
            activebackground=CLR["bg"],
        ).pack(side="left", padx=px(8))
        self.open_folder_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            opts,
            text=t("exporter.open_folder"),
            variable=self.open_folder_var,
            bg=CLR["bg"],
            fg=CLR["fg"],
            selectcolor=CLR["input_bg"],
            activebackground=CLR["bg"],
        ).pack(side="left", padx=px(8))

        # Export button
        btn_row = tk.Frame(self._inner, bg=CLR["bg"])
        btn_row.pack(fill="x", pady=px(12, 6))
        self.btn_render = self.make_render_btn(
            btn_row, t("exporter.export_btn"), self._export, width=30
        )
        self.btn_render.pack(pady=px(4))

    def _build_console_section(self) -> None:
        self.console = self.make_console_block(
            self._inner, height=8, bg=CLR["bg"], padx=px(20), pady=px(4, 14)
        )
