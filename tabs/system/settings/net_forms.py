"""Settings: the Network tab's own forms - your own proxy, certificates, mirrors
and the connection details (each a section of a NetForm)."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from functools import partial
from tkinter import ttk

from core import tasks
from core.i18n import t
from core.network import local_addresses
from core.scaling import px
from core.settings_labels import connection_rows
from tabs.base_tab import form_row
from tabs.kit import dialogs
from tabs.kit.tktyped import on_write
from tabs.system.settings.shared import NetForm


def own_proxy(form: NetForm, custom: Callable[[], object]) -> None:
    """Your own proxy: its kind, address, login, strict mode and Tor retries
    (*custom* when the address is typed: that's the custom situation)."""
    section = form.section
    hint = form.hint
    var = form.var

    # ── Own proxy ────────────────────────────────────────────────────────
    own = section(t("advanced_settings.your_own_proxy"))
    var("network.mode")
    g = tk.Frame(own)
    g.pack(anchor="w")
    form_row(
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
    form_row(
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
    tk.Label(r, text=t("advanced_settings.when_a_site_blocks_tor_retry_through")).pack(side="left")
    tk.Spinbox(r, from_=0, to=50, width=4, textvariable=var("network.tor_retries")).pack(
        side="left", padx=px(4)
    )
    tk.Label(r, text=t("advanced_settings.times_0_off")).pack(side="left")
    hint(
        own,
        t("advanced_settings.proxies_that_sign_you_in_automatically_with"),
    )
    for key in ("network.proxy_scheme", "network.proxy_host", "network.proxy_port"):
        on_write(form.variables[key], custom)


def _choose_certificate(ca: tk.StringVar) -> None:
    path = dialogs.askopenfilename(
        filetypes=[("Certificates", "*.pem *.crt *.cer"), ("All files", "*")]
    )
    ca.set(path or ca.get())


def certificates(form: NetForm) -> None:
    """The certificates trusted (the computer's own, an extra file) and checking them."""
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
        command=partial(_choose_certificate, ca),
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


def mirrors(form: NetForm) -> None:
    """Mirrors for the speech models and for GitHub downloads."""
    section = form.section
    hint = form.hint
    var = form.var

    # ── Mirrors ──────────────────────────────────────────────────────────
    mir = section(t("advanced_settings.mirrors_when_download_sites_are_blocked"))
    g = tk.Frame(mir)
    g.pack(anchor="w")
    form_row(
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
    form_row(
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


def connection_details(form: NetForm) -> None:
    """Timeouts, the local address, a wrapper, the IP version and plain HTTP."""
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
        form_row(g, i, label, box, pady=2)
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
        if key not in form.variables:
            var(key)
