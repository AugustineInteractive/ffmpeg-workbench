"""Settings: the Network page - situations, proxies, certificates, mirrors and the
connection test."""

from __future__ import annotations

import logging
import tkinter as tk
from collections.abc import Callable
from functools import partial
from tkinter import messagebox, ttk

from core import tasks
from core.i18n import (
    t,
    t_or,
)
from core.network import local_addresses
from core.scaling import px
from core.settings import update
from tabs.base_tab import CLR, UI_FONT
from tabs.kit import dialogs
from tabs.kit.tktyped import on_write
from tabs.system.settings.privacy import PrivacyPart
from tabs.system.settings.shared import (
    SITUATION_BLURBS,
    FormVar,
    NetForm,
    connection_rows,
    set_form,
)
from tabs.widgets import scroll_body

logger = logging.getLogger("crossfader.system.advanced_settings")


class NetworkPart(PrivacyPart):
    """Settings: the Network page - situations, proxies, certificates, mirrors and the"""

    # ─── Networking ───────────────────────────────────────────────────────────
    def _build_networking_tab(self, nb: ttk.Notebook) -> None:
        from core import network as _net

        f = ttk.Frame(nb)
        nb.add(f, text=t("advanced_settings.network"))
        body = scroll_body(f)
        self._net_vars: dict[str, FormVar] = {}
        form = NetForm(body, _net.get(), self._net_vars)
        for build in (
            self._net_now,
            self._net_situations,
            self._net_own_proxy,
            self._net_certificates,
            self._net_mirrors,
            self._net_details,
        ):
            build(form)

    def _net_now(self, form: NetForm) -> None:
        from core import sysproxy

        section = form.section
        body = form.body

        # ── What happens now ─────────────────────────────────────────────────
        now = section(t("advanced_settings.right_now"))
        self._net_now_lbl = tk.Label(
            now,
            text=t("advanced_settings.checking"),
            anchor="w",
            justify="left",
            wraplength=px(760),
            font=(UI_FONT, 10, "bold"),
        )
        self._net_now_lbl.pack(anchor="w", fill="x")
        self._net_sys_lbl = tk.Label(
            now, text="", anchor="w", justify="left", wraplength=px(760), fg=CLR["fgdim"]
        )
        self._net_sys_lbl.pack(anchor="w", fill="x")
        row = tk.Frame(now)
        row.pack(anchor="w", pady=px(6, 0))
        tk.Button(
            row, text=t("advanced_settings.test_the_connection"), command=self._net_test
        ).pack(side="left")
        tk.Button(
            row, text=t("btn.save"), bg=CLR["green"], fg="white", command=self._net_save
        ).pack(side="left", padx=px(6))
        tk.Button(
            row,
            text=t("advanced_settings.reset_everything"),
            fg=CLR["red"],
            command=self._net_reset_all,
        ).pack(side="left")
        self._net_status_lbl = tk.Label(
            now, text="", anchor="w", justify="left", wraplength=px(760)
        )
        self._net_status_lbl.pack(anchor="w", fill="x", pady=px(4, 0))

        special = sysproxy.special_system()
        if special:
            self._build_tor_system_section(body, special)

    def _net_pick(self, situation: str) -> None:
        self._net_situation_var.set(situation)
        self._net_choose(situation)

    def _net_situations(self, form: NetForm) -> None:
        from core import network as _net

        section = form.section
        cfg = form.cfg

        # ── Situations ───────────────────────────────────────────────────────
        sit = section(t("advanced_settings.how_should_the_app_connect"))
        apps = [
            x
            for x in _net.SITUATIONS
            if x[0] not in ("auto", "direct", "offline", "tor", "tor_browser")
        ]
        tors = [x for x in _net.SITUATIONS if x.id in ("tor_browser", "tor")]
        self._net_app_labels = {title: sid for sid, title, _d, _v in apps}
        self._net_tor_labels = {title: sid for sid, title, _d, _v in tors}
        current = self._net_situation(cfg)
        kind = (
            "app"
            if current in self._net_app_labels.values()
            else "tor"
            if current in self._net_tor_labels.values()
            else current
        )
        self._net_situation_var = tk.StringVar(value=kind)

        def app_box(parent: tk.Misc) -> None:
            self._net_app_var = self._net_pick_list(
                parent, "app", self._net_app_labels, current, 44
            )
            tk.Button(parent, text=t("advanced_settings.find"), command=self._net_find_local).pack(
                side="left"
            )

        def tor_box(parent: tk.Misc) -> None:
            self._net_tor_var = self._net_pick_list(
                parent, "tor", self._net_tor_labels, current, 34
            )

        desc = {sid: SITUATION_BLURBS.get(sid, d) for sid, _t, d, _v in _net.SITUATIONS}
        radio = partial(self._net_radio, sit)
        radio(
            "auto", t("advanced_settings.automatic_follow_this_computer_s_settings"), desc["auto"]
        )
        radio("direct", t("advanced_settings.no_proxy_connect_directly"), desc["direct"])
        radio(
            "app",
            t("advanced_settings.a_proxy_app_on_this_computer"),
            t("advanced_settings.clash_v2rayn_shadowsocks_nekoray_hiddify_privoxy"),
            app_box,
        )
        radio(
            "tor",
            t("advanced_settings.tor"),
            t("advanced_settings.everything_goes_through_tor_and_nothing_goes"),
            tor_box,
        )
        radio("custom", t("advanced_settings.my_own_proxy_details_below"))
        radio("offline", t("advanced_settings.offline_never_use_the_network"), desc["offline"])
        self._net_found_lbl = tk.Label(sit, text="", fg=CLR["fgdim"])
        self._net_found_lbl.pack(anchor="w", padx=px(24, 0))
        self._net_found_frame = tk.Frame(sit)
        self._net_found_frame.pack(anchor="w", padx=px(24, 0))

    def _net_radio(
        self,
        sit: tk.LabelFrame,
        value: str,
        text: str,
        desc: str = "",
        extra: Callable[[tk.Frame], object] | None = None,
    ) -> None:
        """One way of connecting: its radio button, any extra controls beside it, and a note."""
        r = tk.Frame(sit)
        r.pack(anchor="w", fill="x", pady=px(2))
        top = tk.Frame(r)
        top.pack(anchor="w")
        tk.Radiobutton(
            top,
            text=text,
            variable=self._net_situation_var,
            value=value,
            command=lambda: self._net_choose(value),
        ).pack(side="left")
        if extra:
            extra(top)
        if desc:
            tk.Label(
                r, text=desc, fg=CLR["fgdim"], font=(UI_FONT, 8), wraplength=px(720), justify="left"
            ).pack(anchor="w", padx=px(24, 0))

    def _net_pick_list(
        self, parent: tk.Misc, kind: str, labels: dict[str, str], current: str, width: int
    ) -> tk.StringVar:
        """Which proxy app (or which Tor): the current one, else the first."""
        var = tk.StringVar(
            value=next((t_ for t_, i in labels.items() if i == current), next(iter(labels)))
        )
        cb = ttk.Combobox(
            parent, textvariable=var, values=list(labels), state="readonly", width=width
        )
        cb.pack(side="left", padx=px(6))
        cb.bind("<<ComboboxSelected>>", lambda _e: self._net_pick(kind))
        return var

    def _net_own_proxy(self, form: NetForm) -> None:
        section = form.section
        hint = form.hint
        var = form.var

        # ── Own proxy ────────────────────────────────────────────────────────
        own = section(t("advanced_settings.your_own_proxy"))
        var("network.mode")
        g = tk.Frame(own)
        g.pack(anchor="w")
        self.form_row(
            g,
            0,
            t("mixer.track_type_col"),
            ttk.Combobox(
                g,
                textvariable=var("network.proxy_scheme"),
                state="readonly",
                width=9,
                values=["http", "https", "socks5h", "socks5", "socks4a", "socks4"],
            ),
            tk.Label(g, text=t("advanced_settings.address")),
            tk.Entry(g, textvariable=var("network.proxy_host"), width=26),
            tk.Label(g, text=t("advanced_settings.port")),
            tk.Entry(g, textvariable=var("network.proxy_port"), width=7),
        )
        self.form_row(
            g,
            1,
            t("advanced_settings.username"),
            tk.Entry(g, textvariable=var("network.proxy_user"), width=18),
            tk.Label(g, text=t("advanced_settings.password")),
            tk.Entry(g, textvariable=var("network.proxy_pass"), width=18, show="•"),
            pady=4,
        )
        tk.Checkbutton(
            own,
            text=t("advanced_settings.strict_never_connect_without_this_proxy_for"),
            variable=var("network.strict"),
        ).pack(anchor="w")
        r = tk.Frame(own)
        r.pack(anchor="w", pady=px(2))
        tk.Label(r, text=t("advanced_settings.when_a_site_blocks_tor_retry_through")).pack(
            side="left"
        )
        tk.Spinbox(r, from_=0, to=50, width=4, textvariable=var("network.tor_retries")).pack(
            side="left", padx=px(4)
        )
        tk.Label(r, text=t("advanced_settings.times_0_off")).pack(side="left")
        hint(
            own,
            t("advanced_settings.proxies_that_sign_you_in_automatically_with"),
        )
        for key in ("network.proxy_scheme", "network.proxy_host", "network.proxy_port"):
            on_write(self._net_vars[key], lambda: self._net_situation_var.set("custom"))

    def _choose_certificate(self, ca: tk.StringVar) -> None:
        path = dialogs.askopenfilename(
            filetypes=[("Certificates", "*.pem *.crt *.cer"), ("All files", "*")]
        )
        ca.set(path or ca.get())

    def _net_certificates(self, form: NetForm) -> None:
        section = form.section
        hint = form.hint
        var = form.var
        text_var = form.text_var

        # ── Certificates ─────────────────────────────────────────────────────
        cert = section(t("advanced_settings.security_certificates"))
        tk.Checkbutton(
            cert,
            text=t("advanced_settings.trust_this_computer_s_certificates_needed_on"),
            variable=var("network.system_certs"),
        ).pack(anchor="w")
        r = tk.Frame(cert)
        r.pack(anchor="w", fill="x", pady=px(2))
        tk.Label(r, text=t("advanced_settings.extra_certificate_file_pem")).pack(side="left")
        ca = text_var("network.extra_ca")
        tk.Entry(r, textvariable=ca, width=44).pack(side="left", padx=px(4))
        tk.Button(
            r,
            text=t("scene_detect.choose"),
            command=partial(self._choose_certificate, ca),
        ).pack(side="left")
        tk.Checkbutton(
            cert,
            text=t("advanced_settings.check_certificates_at_all_turning_this_off"),
            variable=var("network.verify_ssl"),
        ).pack(anchor="w")
        hint(
            cert,
            t("advanced_settings.security_products_such_as_zscaler_netskope_or"),
        )

    def _net_mirrors(self, form: NetForm) -> None:
        section = form.section
        hint = form.hint
        var = form.var

        # ── Mirrors ──────────────────────────────────────────────────────────
        mir = section(t("advanced_settings.mirrors_when_download_sites_are_blocked"))
        g = tk.Frame(mir)
        g.pack(anchor="w")
        self.form_row(
            g,
            0,
            t("advanced_settings.speech_models_hugging_face_mirror"),
            ttk.Combobox(
                g,
                textvariable=var("network.hf_mirror"),
                width=36,
                values=["", "https://hf-mirror.com"],
            ),
        )
        self.form_row(
            g,
            1,
            t("advanced_settings.github_download_prefix"),
            ttk.Combobox(
                g,
                textvariable=var("network.github_mirror"),
                width=36,
                values=["", "https://ghfast.top/", "https://gh-proxy.com/"],
            ),
        )
        hint(
            mir,
            t("advanced_settings.downloads_are_checked_against_fixed_sha_256"),
        )

    def _net_details(self, form: NetForm) -> None:
        from core import network as _net

        section = form.section
        hint = form.hint
        var = form.var

        # ── Connection details ───────────────────────────────────────────────
        con = section(t("advanced_settings.connection_details"))
        g = tk.Frame(con)
        g.pack(anchor="w")
        rows = connection_rows()
        for i, (label, key, width) in enumerate(rows):
            if key == "network.source_address":
                box = ttk.Combobox(g, textvariable=var(key), width=width, values=[""])
                tasks.submit(
                    local_addresses,
                    name="LocalAddresses",  # asks `ip`: not on the UI thread
                    on_done=lambda found, cb=box: cb.config(values=["", *found]),
                )
            elif key == "network.wrapper":
                box = ttk.Combobox(
                    g,
                    textvariable=var(key),
                    width=width,
                    values=["", "mullvad-exclude", "proxychains4 -q", "torsocks"],
                )
            else:
                box = tk.Entry(g, textvariable=var(key), width=width)
            self.form_row(g, i, label, box, pady=2)
        r = tk.Frame(con)
        r.pack(anchor="w", pady=px(2))
        tk.Label(r, text=t("advanced_settings.internet_protocol")).pack(side="left")
        ttk.Combobox(
            r,
            textvariable=var("network.ip_version"),
            values=["auto", "ipv4", "ipv6"],
            state="readonly",
            width=6,
        ).pack(side="left", padx=px(4))
        tk.Checkbutton(
            r,
            text=t("advanced_settings.allow_plain_unencrypted_http"),
            variable=var("network.allow_http"),
        ).pack(side="left", padx=px(10))
        hint(
            con,
            t("advanced_settings.the_local_address_only_helps_where_the"),
        )
        for key in _net.DEFAULTS:
            if key not in self._net_vars:
                var(key)
        self._net_refresh_now()

    def _net_choose(self, kind: str) -> None:
        if kind == "app":
            self._net_apply_preset(self._net_app_labels.get(self._net_app_var.get(), "clash"))
        elif kind == "tor":
            self._net_apply_preset(self._net_tor_labels.get(self._net_tor_var.get(), "tor_browser"))
        else:
            self._net_apply_preset(kind)

    def _net_situation(self, cfg: dict[str, bool | str]) -> str:
        from core import network as _net

        m = _net.mode(cfg)
        if m in ("auto", "direct", "offline"):
            return m
        for sid, _t, _d, values in _net.SITUATIONS:
            if values.get("network.mode") == "manual" and all(
                str(cfg.get(k)) == str(v) for k, v in values.items() if k != "network.proxy_enabled"
            ):
                return sid
        return "custom"

    def _net_refresh_now(self) -> None:
        from core import network as _net
        from core import sysproxy

        def work() -> tuple[str, str]:
            try:
                now = _net.describe()
                system = sysproxy.system_config(refresh=True).describe()
            except Exception as exc:  # never let a lookup break the settings page
                logger.debug("work: best-effort step failed", exc_info=True)
                now, system = f"Couldn't check: {exc}", ""
            return now, system

        def done(res: tuple[str, str]) -> None:
            try:
                self._net_now_lbl.config(text=res[0])
                self._net_sys_lbl.config(
                    text=t_or(
                        "settings.system_proxy_is", "This computer's own setting: {setting}"
                    ).format(setting=res[1])
                    if res[1]
                    else ""
                )
            except tk.TclError:
                pass

        tasks.submit(work, on_done=done, on_error=lambda e: None, name="NetDescribe")

    def _net_find_local(self) -> None:
        from core import network as _net

        self._net_found_lbl.config(text=t("advanced_settings.looking"))
        for w in self._net_found_frame.winfo_children():
            w.destroy()

        def done(found: list[tuple[int, str, str]]) -> None:
            if not found:
                self._net_found_lbl.config(
                    text=t("advanced_settings.no_proxy_apps_found_on_the_usual")
                )
                return
            self._net_found_lbl.config(text=t("advanced_settings.found_found", found=len(found)))
            for port, scheme, label in found:
                tk.Button(
                    self._net_found_frame,
                    text=t(
                        "advanced_settings.use_label_scheme_127_0_0_1",
                        label=label,
                        scheme=scheme,
                        port=port,
                    ),
                    relief="flat",
                    command=partial(self._net_use_local, scheme, port),
                ).pack(anchor="w")

        tasks.submit(
            _net.find_local_proxies,
            on_done=done,
            on_error=lambda e: self._net_found_lbl.config(text=str(e)),
            name="ProxyProbe",
        )

    def _net_use_local(self, scheme: str, port: int) -> None:
        set_form(self._net_vars["network.mode"], "manual")
        set_form(self._net_vars["network.proxy_enabled"], True)
        set_form(self._net_vars["network.proxy_scheme"], scheme)
        set_form(self._net_vars["network.proxy_host"], "127.0.0.1")
        set_form(self._net_vars["network.proxy_port"], str(port))
        self._net_situation_var.set("custom")
        self._net_status_lbl.config(
            text=t("advanced_settings.filled_in_click_test_then_save"), fg=CLR["fgdim"]
        )

    def _net_collect(self) -> dict[str, object]:
        """Read every form variable into a settings-ready dict."""
        from core import network as _net

        out: dict[str, object] = {}
        for key, var in self._net_vars.items():
            default = _net.DEFAULTS[key]
            v = var.get()
            if isinstance(default, bool):
                out[key] = bool(v)
            else:
                out[key] = v
        return out

    def _net_save(self) -> None:
        values = self._net_collect()
        if self._net_situation_var.get() == "custom" or values.get("network.mode") == "manual":
            values["network.mode"] = (
                "manual" if values.get("network.proxy_port") else values.get("network.mode")
            )
            values["network.proxy_enabled"] = values["network.mode"] == "manual"
        ok = update(values)
        self._net_refresh_now()
        self._net_status_lbl.config(
            text=("Saved." if ok else "Save failed."), fg=(CLR["green"] if ok else CLR["red"])
        )

    def _net_test(self) -> None:
        from core import network as _net

        # Test against the *form* values, not the saved ones, so the user
        # can validate before clicking Save.
        cfg = dict(_net.DEFAULTS)
        cfg.update(self._net_collect())
        self._net_status_lbl.config(text=t("advanced_settings.testing"), fg=CLR["fgdim"])
        self.update_idletasks()

        def _work() -> None:
            ok, msg = _net.test(cfg=cfg)
            colour = CLR["green"] if ok else CLR["red"]
            text = ("Connection OK: " + msg) if ok else ("Connection failed: " + msg)
            self.after(0, partial(self._net_status_lbl.config, text=text, fg=colour))

        tasks.submit(_work)

    def _net_reset_field(self, key: str) -> None:
        from core import network as _net

        if key not in _net.DEFAULTS:
            return
        default = _net.DEFAULTS[key]
        var = self._net_vars.get(key)
        if var is None:
            return
        set_form(var, default)
        self._net_status_lbl.config(
            text=t("advanced_settings.key2_reset_not_saved_yet", key2=key), fg=CLR["fgdim"]
        )

    def _net_reset_all(self) -> None:
        from core import network as _net

        if not messagebox.askyesno(
            t("advanced_settings.reset_networking"),
            t("advanced_settings.reset_every_networking_setting_to_its_default"),
        ):
            return
        _net.reset_all()
        # Refresh form variables from defaults.
        for key, default in _net.DEFAULTS.items():
            var = self._net_vars.get(key)
            if var is None:
                continue
            set_form(var, default)
        self._net_status_lbl.config(
            text=t("advanced_settings.all_networking_settings_reset_to_defaults_and"),
            fg=CLR["green"],
        )

    def _net_apply_preset(self, preset_id: str) -> None:
        from core import network as _net

        if preset_id == "custom":
            set_form(self._net_vars["network.mode"], "manual")
            set_form(self._net_vars["network.proxy_enabled"], True)
            return
        preset = _net.PRESETS.get(preset_id, {})
        if not preset:
            return
        # Apply preset values to the form variables (don't save until the
        # user clicks Save, so they can review and tweak first).
        for key, value in preset.items():
            var = self._net_vars.get(key)
            if var is None:
                continue
            set_form(var, value)
        self._net_status_lbl.config(
            text=t("advanced_settings.chosen_click_save_or_test_first"), fg=CLR["fgdim"]
        )
