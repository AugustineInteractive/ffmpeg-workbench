"""Settings: the Appearance pages - themes, custom colours and the falling stars."""

from __future__ import annotations

import contextlib
import logging
import tkinter as tk
from functools import partial
from tkinter import ttk

from core import settings
from core.i18n import (
    t,
    t_or,
)
from core.scaling import px, scale_drawing
from core.settings import update
from core.skins import (
    CUSTOM_DEFAULTS,
    SKINS,
    ColourKey,
    Skin,
    get_skin,
    load_skin_name,
    save_custom_colour,
    save_skin_name,
)
from tabs.base_tab import CLR, MONO_FONT, UI_FONT
from tabs.kit.stars import set_star_count, set_star_speed
from tabs.kit.widgets import ColourButton, normal_colour
from tabs.system.settings.network import NetworkPart
from tabs.system.settings.shared import THEME_BLURBS, THEME_NAMES, custom_sections, theme_code
from tabs.widgets import scroll_body

logger = logging.getLogger("crossfader.system.advanced_settings")


class AppearancePart(NetworkPart):
    """Settings: the Appearance pages - themes, custom colours and the falling stars."""

    # ─── Skins ────────────────────────────────────────────────────────────────
    def _build_skins_tab(self, nb: ttk.Notebook) -> None:
        outer = ttk.Frame(nb)
        nb.add(outer, text=t("advanced_settings.skins"))

        # Inner notebook: Themes | Custom
        inner_nb = ttk.Notebook(outer)
        inner_nb.pack(fill="both", expand=True, padx=px(8), pady=px(8))

        self._build_themes_subtab(inner_nb)
        self._build_custom_subtab(inner_nb)

    # ── Themes sub-tab ────────────────────────────────────────────────────────
    def _build_themes_subtab(self, inner_nb: ttk.Notebook) -> None:
        current_skin, f = self._build_skin_cards(inner_nb)
        self._build_skin_apply(f)
        self._build_star_speed(f)
        self._build_star_density(current_skin)

    def _build_skin_cards(self, inner_nb: ttk.Notebook) -> tuple[str, ttk.Frame]:
        f = ttk.Frame(inner_nb)
        inner_nb.add(f, text=t("advanced_settings.themes"))

        tk.Label(f, text=t("adv.skins_title"), font=(UI_FONT, 12, "bold")).pack(pady=px(16, 4))
        tk.Label(f, text=t("adv.skins_subtitle"), fg=CLR["fgdim"]).pack()

        current_skin = load_skin_name()
        self._skin_var = tk.StringVar(value=current_skin)

        # Scrollable card grid
        holder = tk.Frame(f)
        holder.pack(fill="both", expand=True, padx=px(8), pady=px(8))
        grid_host = scroll_body(holder)

        # Theme cards (exclude "Custom" - it lives in the Custom tab)
        theme_names = [n for n in SKINS if n != "Custom"]
        COLS = 3
        self._skin_previews: dict[str, tk.Canvas] = {}

        for idx, name in enumerate(theme_names):
            self._skin_card(grid_host, idx, name, COLS)
        return current_skin, f

    def _skin_card(self, grid_host: tk.Frame, idx: int, name: str, cols: int) -> None:
        """One theme: its preview, name, description and Select button, in skin colours."""
        skin = SKINS[name]
        row, col = divmod(idx, cols)

        card = tk.Frame(
            grid_host,
            relief="raised",
            bd=px(2),
            bg=skin["sb_bg"],
            highlightthickness=px(3),
            highlightbackground=skin["accent"],
        )
        card.grid(row=row, column=col, padx=px(10), pady=px(10), sticky="nsew")
        grid_host.columnconfigure(col, weight=1)

        self._skin_previews[name] = self._skin_preview(card, name, skin)

        tk.Label(
            card,
            text=THEME_NAMES.get(theme_code(name), name),
            font=(UI_FONT, 11, "bold"),
            bg=skin["sb_bg"],
            fg=skin["accent"],
        ).pack()
        tk.Label(
            card,
            text=THEME_BLURBS.get(theme_code(name), skin["desc"]),
            font=(UI_FONT, 8),
            bg=skin["sb_bg"],
            fg=skin["sb_btn"],
            wraplength=px(170),
            justify="center",
        ).pack(pady=px(2, 6))

        rb = tk.Radiobutton(
            card,
            text=t("advanced_settings.select_this_skin"),
            variable=self._skin_var,
            value=name,
            bg=skin["sb_bg"],
            fg=skin["accent"],
            selectcolor=skin["sb_active"],
            activebackground=skin["sb_hover"],
            font=(UI_FONT, 9),
            command=lambda n=name: self._on_skin_select(n),
        )
        rb.pack(pady=px(0, 8))

    @staticmethod
    def _skin_preview(card: tk.Frame, name: str, skin: Skin) -> tk.Canvas:
        """A miniature of the window in this skin: sidebar, buttons, title bar (and stars)."""
        c = tk.Canvas(card, width=px(180), height=px(80), bg=skin["sb_bg"], highlightthickness=0)
        c.pack(pady=px(8, 4))
        c.create_rectangle(0, 0, 40, 80, fill=skin["sb_bg"], outline="")
        c.create_rectangle(42, 0, 180, 80, fill=skin.get("content", "#1E1E1E"), outline="")
        for i in range(4):
            c.create_rectangle(
                4,
                8 + i * 18,
                36,
                20 + i * 18,
                fill=skin["sb_hover"] if i == 1 else skin["sb_bg"],
                outline="",
            )
            c.create_text(20, 14 + i * 18, text="─", fill=skin["sb_btn"], font=(UI_FONT, 7))
        c.create_rectangle(44, 8, 176, 26, fill=skin["panel"], outline="")
        c.create_text(110, 17, text=name, fill=skin["accent"], font=(UI_FONT, 8, "bold"))
        if skin.get("stars"):
            for sx, sy in [(20, 5), (60, 15), (120, 8), (155, 30), (80, 55), (30, 65)]:
                c.create_text(sx, sy, text="✦", fill=skin["accent"], font=(UI_FONT, 6))
        scale_drawing(c)
        return c

    def _build_skin_apply(self, f: ttk.Frame) -> None:
        apply_f = tk.Frame(f)
        apply_f.pack(pady=px(10))
        tk.Button(
            apply_f,
            text=t("advanced_settings.apply_skin_now"),
            bg=CLR["accent"],
            fg="black",
            font=(UI_FONT, 12, "bold"),
            command=self._apply_skin,
        ).pack(side="left", padx=px(8))
        self._skin_status = tk.Label(apply_f, text="", fg=CLR["green"])
        self._skin_status.pack(side="left", padx=px(8))

        tk.Label(
            f,
            text=(t("advanced_settings.mystical_includes_animated_falling_star_particle")),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
        ).pack(pady=px(2, 6))

    def _build_star_speed(self, f: ttk.Frame) -> None:
        """Star speed control (only visible when Mystical is active)."""
        self._star_speed_frame = tk.LabelFrame(
            f, text=t("advanced_settings.star_speed"), padx=px(16), pady=px(10)
        )

        speed_row = tk.Frame(self._star_speed_frame)
        speed_row.pack(fill="x")
        tk.Label(speed_row, text=t("adv.star_slow"), font=(UI_FONT, 8), fg=CLR["fgdim"]).pack(
            side="left"
        )

        saved_speed = settings.STAR_SPEED.get()
        self._star_speed_var = tk.DoubleVar(value=saved_speed)

        speed_slider = tk.Scale(
            speed_row,
            from_=0.15,
            to=4.0,
            resolution=0.05,
            orient="horizontal",
            variable=self._star_speed_var,
            showvalue=False,
            length=px(280),
            command=self._on_star_speed_change,
            bg="#3D1060",
            activebackground="#A840BC",
            troughcolor="#28184A",
            highlightthickness=px(1),
            highlightbackground="#6A2F8A",
            sliderrelief="raised",
            bd=px(2),
        )
        speed_slider.pack(side="left", padx=px(8), fill="x", expand=True)
        tk.Label(speed_row, text=t("adv.star_fast"), font=(UI_FONT, 8), fg=CLR["fgdim"]).pack(
            side="left"
        )

        self._star_speed_lbl = tk.Label(
            self._star_speed_frame,
            text=self._speed_label(saved_speed),
            font=(UI_FONT, 8),
            fg=CLR["fgdim"],
        )
        self._star_speed_lbl.pack()

    def _build_star_density(self, current_skin: str) -> None:
        """Star density (count)."""
        tk.Frame(self._star_speed_frame, height=px(6)).pack()  # spacer

        density_row = tk.Frame(self._star_speed_frame)
        density_row.pack(fill="x")
        tk.Label(density_row, text="Few", font=(UI_FONT, 8), fg=CLR["fgdim"]).pack(side="left")

        saved_count = settings.STAR_COUNT.get()
        self._star_count_var = tk.IntVar(value=saved_count)

        density_slider = tk.Scale(
            density_row,
            from_=10,
            to=120,
            resolution=1,
            orient="horizontal",
            variable=self._star_count_var,
            showvalue=False,
            length=px(280),
            command=self._on_star_count_change,
            bg="#3D1060",
            activebackground="#A840BC",
            troughcolor="#28184A",
            highlightthickness=px(1),
            highlightbackground="#6A2F8A",
            sliderrelief="raised",
            bd=px(2),
        )
        density_slider.pack(side="left", padx=px(8), fill="x", expand=True)
        tk.Label(density_row, text=t("adv.star_many"), font=(UI_FONT, 8), fg=CLR["fgdim"]).pack(
            side="left"
        )

        self._star_count_lbl = tk.Label(
            self._star_speed_frame,
            text=t("advanced_settings.saved_count_stars", saved_count=saved_count),
            font=(UI_FONT, 8),
            fg=CLR["fgdim"],
        )
        self._star_count_lbl.pack()

        self._update_star_speed_visibility(current_skin)

    # ── Custom skin sub-tab ───────────────────────────────────────────────────
    def _build_custom_subtab(self, inner_nb: ttk.Notebook) -> None:
        """Scrollable color-property editor for the 'Custom' skin."""
        current_custom, inner, sections = self._build_custom_header(inner_nb)
        self._build_custom_colour_rows(current_custom, inner, sections)
        self._build_custom_reset(inner)

    def _build_custom_header(
        self, inner_nb: ttk.Notebook
    ) -> tuple[Skin, tk.Frame, list[tuple[str, list[tuple[str, ColourKey]]]]]:
        f = ttk.Frame(inner_nb)
        inner_nb.add(f, text=t("advanced_settings.custom"))

        # Header
        hdr = tk.Frame(f)
        hdr.pack(fill="x", padx=px(16), pady=px(14, 4))
        tk.Label(hdr, text=t("adv.custom_title"), font=(UI_FONT, 12, "bold")).pack(side="left")
        tk.Button(
            hdr,
            text=t("advanced_settings.apply_custom_skin"),
            bg=CLR["accent"],
            fg="black",
            font=(UI_FONT, 10, "bold"),
            command=self._apply_custom_skin,
        ).pack(side="right", padx=px(4))
        self._custom_status = tk.Label(hdr, text="", fg=CLR["green"])
        self._custom_status.pack(side="right", padx=px(8))

        tk.Label(f, text=t("adv.custom_subtitle"), fg=CLR["fgdim"], font=(UI_FONT, 9)).pack(
            pady=px(0, 8)
        )

        # Scrollable area
        wrapper = tk.Frame(f)
        wrapper.pack(fill="both", expand=True, padx=px(12))

        inner = scroll_body(wrapper)

        # Load current custom colors
        current_custom = get_skin("Custom")
        self._custom_vars: dict[str, tk.StringVar] = {}
        self._custom_swatches: dict[str, ColourButton] = {}

        sections = custom_sections()
        return current_custom, inner, sections

    def _build_custom_colour_rows(
        self,
        current_custom: Skin,
        inner: tk.Frame,
        sections: list[tuple[str, list[tuple[str, ColourKey]]]],
    ) -> None:
        for section_title, props in sections:
            sec_frame = tk.LabelFrame(inner, text=f"  {section_title}  ", padx=px(12), pady=px(10))
            sec_frame.pack(fill="x", padx=px(8), pady=px(8, 4))
            for label_text, key in props:
                initial = current_custom.get(key) or CUSTOM_DEFAULTS.get(key) or "#222222"
                self._custom_colour_row(sec_frame, key, label_text, initial)

    def _custom_colour_row(self, parent: tk.Misc, key: str, label_text: str, initial: str) -> None:
        """One colour of the custom skin: name, swatch (click to pick), hex field."""
        row = tk.Frame(parent)
        row.pack(fill="x", pady=px(3))
        var = tk.StringVar(value=initial)
        self._custom_vars[key] = var
        tk.Label(row, text=label_text, width=26, anchor="w", font=(UI_FONT, 9)).pack(side="left")
        swatch = ColourButton(
            row,
            initial,
            text=t("advanced_settings.pick"),
            on_change=partial(self._custom_picked, key),
        )
        swatch.pack(side="left", padx=px(4, 2))
        self._custom_swatches[key] = swatch
        entry = tk.Entry(row, textvariable=var, width=9, font=(MONO_FONT, 9))
        entry.pack(side="left", padx=px(2))
        entry.bind("<FocusOut>", partial(self._custom_typed, key))
        entry.bind("<Return>", partial(self._custom_typed, key))

    def _custom_picked(self, key: str, colour: str) -> None:
        self._custom_vars[key].set(colour)
        self._save_custom(key, colour)

    def _custom_typed(self, key: str, _event: object = None) -> None:
        """A hex colour typed in the field (ignored until it is one)."""
        try:
            colour = normal_colour(self._custom_vars[key].get())
        except ValueError:
            return
        self._custom_swatches[key].set(colour)
        self._save_custom(key, colour)

    def _save_custom(self, key: str, colour: str) -> None:
        save_custom_colour(key, colour)
        self._custom_status.config(text=t("advanced_settings.saved"), fg=CLR["green"])

    def _build_custom_reset(self, inner: tk.Frame) -> None:
        # Reset to defaults button
        reset_row = tk.Frame(inner)
        reset_row.pack(fill="x", padx=px(8), pady=px(12, 8))
        tk.Button(
            reset_row,
            text=t("advanced_settings.reset_to_defaults"),
            bg=CLR["panel"],
            fg=CLR["fgdim"],
            font=(UI_FONT, 9),
            command=self._reset_custom_defaults,
        ).pack(side="left")

    def _apply_custom_skin(self) -> None:
        """Select 'Custom' and apply it live."""
        self._skin_var.set("Custom")
        self._on_skin_select("Custom")

    def _reset_custom_defaults(self) -> None:
        """Reset all custom color vars to CUSTOM_DEFAULTS."""
        prefix = "custom_color_"
        changes: dict[str, object] = {}
        for key, val in CUSTOM_DEFAULTS.items():
            if isinstance(val, str) and val.startswith("#"):
                self._custom_vars[key].set(val)
                if key in self._custom_swatches:
                    self._custom_swatches[key].set(val)
                changes[f"{prefix}{key}"] = val
        update(changes)
        try:
            self._custom_status.config(
                text=t("advanced_settings.reset_to_defaults_2"), fg=CLR["green"]
            )
        except tk.TclError:
            logger.debug("_reset_custom_defaults: best-effort step failed", exc_info=True)

    def _on_skin_select(self, name: str) -> None:
        """Save and apply the selected skin live, immediately."""
        save_skin_name(name)
        self._update_star_speed_visibility(name)
        shell = self.shell()
        if shell is not None:
            shell.apply_theme(name)
            self._skin_status.config(
                text=t("advanced_settings.name_applied_live", name=name), fg=CLR["accent"]
            )
        else:
            self._skin_status.config(
                text=t("advanced_settings.saved_reopen_to_see_full_effect"), fg=CLR["green"]
            )

    def _apply_skin(self) -> None:
        self._on_skin_select(self._skin_var.get())

    def _update_star_speed_visibility(self, skin_name: str) -> None:
        """Show the star-speed panel only when a stars-enabled skin is active."""
        try:
            skin = get_skin(skin_name)
            if skin.get("stars"):
                self._star_speed_frame.pack(padx=px(20), pady=px(0, 12), fill="x")
            else:
                self._star_speed_frame.pack_forget()
        except (tk.TclError, KeyError):
            logger.debug("_update_star_speed_visibility: best-effort step failed", exc_info=True)

    @staticmethod
    def _speed_label(mult: float) -> str:
        if mult < 0.4:
            return t_or("settings.speed_very_slow", "Very slow")
        if mult < 0.75:
            return t_or("settings.speed_slow", "Slow")
        if mult < 1.35:
            return t_or("settings.speed_default", "Default")
        if mult < 2.2:
            return t_or("settings.speed_fast", "Fast")
        return t_or("settings.speed_very_fast", "Very fast")

    def _on_star_speed_change(self, value: str) -> None:
        mult = float(value)
        set_star_speed(mult)
        try:
            self._star_speed_lbl.config(text=self._speed_label(mult))
        except tk.TclError:
            logger.debug("_on_star_speed_change: best-effort step failed", exc_info=True)
        settings.STAR_SPEED.set(float(mult))

    def _on_star_count_change(self, value: str) -> None:
        count = int(float(value))
        set_star_count(count)
        with contextlib.suppress(tk.TclError):
            self._star_count_lbl.config(text=t("advanced_settings.count_stars", count=count))
        settings.STAR_COUNT.set(count)
        # restart the stars so the new density shows at once
        shell = self.shell()
        if shell is not None and get_skin(load_skin_name()).get("stars"):
            shell.apply_theme(load_skin_name())
