"""Settings: the Network section - how the app connects (situations), your own
proxy, certificates, mirrors, connection details and the connection test.

Nothing is kept until Save (Test tries what the form holds now)."""

from __future__ import annotations

import logging
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import network as net
from core import sysproxy, tasks
from core.i18n import t, t_or
from core.network import local_addresses
from core.settings import update
from core.settings_labels import SITUATION_BLURBS, connection_rows
from gui.kit import dialogs
from gui.kit.var import BooleanVar, StringVar
from gui.pages.system.settings.part import Part
from gui.pages.system.settings.tails import TailsPart

logger = logging.getLogger("crossfader.gui")

FormVar = StringVar | BooleanVar  # a network setting: text, or a tick box
SCHEMES = ("http", "https", "socks5h", "socks5", "socks4a", "socks4")
WRAPPERS = ("", "mullvad-exclude", "proxychains4 -q", "torsocks")
HF_MIRRORS = ("", "https://hf-mirror.com")
GITHUB_MIRRORS = ("", "https://ghfast.top/", "https://gh-proxy.com/")
IP_VERSIONS = ("auto", "ipv4", "ipv6")
_NOT_APPS = ("auto", "direct", "offline", "tor", "tor_browser")


def set_form(var: FormVar, value: object) -> None:
    """Put a setting's *value* in its form variable (a tick box takes a bool)."""
    if isinstance(var, BooleanVar):
        var.set(bool(value))
    else:
        var.set(str(value))


def situation_of(cfg: dict[str, Any]) -> str:
    """Which situation the saved settings are ("custom" when none fits)."""
    m = net.mode(cfg)
    if m in ("auto", "direct", "offline"):
        return m
    for sid, _t, _d, values in net.SITUATIONS:
        if values.get("network.mode") == "manual" and all(
            str(cfg.get(k)) == str(v) for k, v in values.items() if k != "network.proxy_enabled"
        ):
            return sid
    return "custom"


def _describe() -> tuple[str, str]:
    try:
        return net.describe(), sysproxy.system_config(refresh=True).describe()
    except Exception as exc:  # never let a lookup break the settings page
        logger.debug("network: describing failed", exc_info=True)
        return f"Couldn't check: {exc}", ""


class NetworkPart(Part):
    """The Network section (see the module's docstring)."""

    nowChanged = Signal()
    foundChanged = Signal()

    def __init__(self) -> None:
        super().__init__()
        cfg = net.get()
        self._net_vars: dict[str, FormVar] = {
            key: BooleanVar(bool(cfg.get(key, default)))
            if isinstance(default, bool)
            else StringVar(str(cfg.get(key, default) or ""))
            for key, default in net.DEFAULTS.items()
        }
        apps = [x for x in net.SITUATIONS if x[0] not in _NOT_APPS]
        tors = [x for x in net.SITUATIONS if x.id in ("tor_browser", "tor")]
        self._net_app_labels = {title: sid for sid, title, _d, _v in apps}
        self._net_tor_labels = {title: sid for sid, title, _d, _v in tors}
        current = situation_of(cfg)
        kind = (
            "app"
            if current in self._net_app_labels.values()
            else "tor"
            if current in self._net_tor_labels.values()
            else current
        )
        self._net_situation_var = StringVar(kind)
        self._net_app_var = StringVar(self._first(self._net_app_labels, current))
        self._net_tor_var = StringVar(self._first(self._net_tor_labels, current))
        self._applying = False
        for key in ("network.proxy_scheme", "network.proxy_host", "network.proxy_port"):
            self._net_vars[key].trace_add("write", lambda *_: self._typed_proxy())
        special = sysproxy.special_system()
        self.tails = TailsPart(special or "")
        self._now = t("advanced_settings.checking")
        self._system = ""
        self._found: list[dict[str, object]] = []
        self._found_text = ""
        self._addresses: list[str] = [""]
        self._shown = False

    @staticmethod
    def _first(labels: dict[str, str], current: str) -> str:
        """The proxy app (or Tor) in use, else the first."""
        return next((title for title, sid in labels.items() if sid == current), next(iter(labels)))

    def on_show(self) -> None:
        if not self._shown:
            self._shown = True
            self.refresh_now()
            tasks.submit(local_addresses, on_done=self._got_addresses, name="LocalAddresses")

    def _got_addresses(self, found: list[str]) -> None:
        self._addresses = ["", *found]
        self.nowChanged.emit()

    # ── what QML shows ────────────────────────────────────────────────────────
    def _g_vars(self) -> dict[str, QObject]:
        return dict(self._net_vars)

    def _g_now(self) -> str:
        return self._now

    def _g_system(self) -> str:
        return self._system

    def _g_found(self) -> list[dict[str, object]]:
        return self._found

    def _g_found_text(self) -> str:
        return self._found_text

    def _g_apps(self) -> list[str]:
        return list(self._net_app_labels)

    def _g_tors(self) -> list[str]:
        return list(self._net_tor_labels)

    def _g_blurbs(self) -> dict[str, str]:
        return {sid: SITUATION_BLURBS.get(sid, d) for sid, _t, d, _v in net.SITUATIONS}

    def _g_details(self) -> list[dict[str, object]]:
        return [{"label": lb, "key": key, "width": w} for lb, key, w in connection_rows()]

    def _g_addresses(self) -> list[str]:
        return self._addresses

    def _g_tails(self) -> QObject:
        return self.tails

    netVars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    now = Property(str, _g_now, notify=nowChanged)  # type: ignore[assignment]
    systemSetting = Property(str, _g_system, notify=nowChanged)  # type: ignore[assignment]
    addresses = Property("QVariantList", _g_addresses, notify=nowChanged)  # type: ignore[assignment]
    found = Property("QVariantList", _g_found, notify=foundChanged)  # type: ignore[assignment]
    foundText = Property(str, _g_found_text, notify=foundChanged)  # type: ignore[assignment]
    appChoices = Property("QVariantList", _g_apps, constant=True)  # type: ignore[assignment]
    torChoices = Property("QVariantList", _g_tors, constant=True)  # type: ignore[assignment]
    blurbs = Property("QVariantMap", _g_blurbs, constant=True)  # type: ignore[assignment]
    details = Property("QVariantList", _g_details, constant=True)  # type: ignore[assignment]
    tailsPart = Property(QObject, _g_tails, constant=True)  # type: ignore[assignment]

    @Slot(result="QVariantList")
    def schemes(self) -> list[str]:
        return list(SCHEMES)

    @Slot(str, result="QVariantList")
    def suggestions(self, key: str) -> list[str]:
        """What a box offers to fill in (it takes anything typed too)."""
        if key == "network.source_address":
            return self._addresses
        return list(
            {
                "network.wrapper": WRAPPERS,
                "network.hf_mirror": HF_MIRRORS,
                "network.github_mirror": GITHUB_MIRRORS,
                "network.ip_version": IP_VERSIONS,
            }.get(key, ())
        )

    # ── what happens now ──────────────────────────────────────────────────────
    def refresh_now(self) -> None:
        tasks.submit(_describe, on_done=self._described, name="NetDescribe")

    def _described(self, res: tuple[str, str]) -> None:
        self._now = res[0]
        self._system = (
            t_or("settings.system_proxy_is", "This computer's own setting: {setting}").format(
                setting=res[1]
            )
            if res[1]
            else ""
        )
        self.nowChanged.emit()

    # ── situations ────────────────────────────────────────────────────────────
    def _typed_proxy(self) -> None:
        """An address typed by hand: that's your own proxy."""
        if not self._applying:
            self._net_situation_var.set("custom")

    @Slot(str)
    def choose(self, kind: str) -> None:
        """A way of connecting picked: its values go in the form (not saved yet)."""
        self._net_situation_var.set(kind)
        if kind == "app":
            self.apply_preset(self._net_app_labels.get(self._net_app_var.get(), "clash"))
        elif kind == "tor":
            self.apply_preset(self._net_tor_labels.get(self._net_tor_var.get(), "tor_browser"))
        else:
            self.apply_preset(kind)

    def apply_preset(self, preset_id: str) -> None:
        self._applying = True
        try:
            if preset_id == "custom":
                set_form(self._net_vars["network.mode"], "manual")
                set_form(self._net_vars["network.proxy_enabled"], True)
                return
            preset = net.PRESETS.get(preset_id, {})
            if not preset:
                return
            for key, value in preset.items():
                var = self._net_vars.get(key)
                if var is not None:
                    set_form(var, value)
        finally:
            self._applying = False
        self.say(t("advanced_settings.chosen_click_save_or_test_first"))

    @Slot()
    def findLocal(self) -> None:
        """Look for proxy apps on the usual ports of this computer."""
        self._found, self._found_text = [], t("advanced_settings.looking")
        self.foundChanged.emit()
        tasks.submit(
            net.find_local_proxies,
            on_done=self._found_local,
            on_error=self._find_failed,
            name="ProxyProbe",
        )

    def _found_local(self, found: list[tuple[int, str, str]]) -> None:
        if not found:
            self._found_text = t("advanced_settings.no_proxy_apps_found_on_the_usual")
        else:
            self._found_text = t("advanced_settings.found_found", found=len(found))
        self._found = [
            {
                "text": t(
                    "advanced_settings.use_label_scheme_127_0_0_1",
                    label=label,
                    scheme=scheme,
                    port=port,
                ),
                "scheme": scheme,
                "port": port,
            }
            for port, scheme, label in found
        ]
        self.foundChanged.emit()

    def _find_failed(self, exc: BaseException) -> None:
        self._found_text = str(exc)
        self.foundChanged.emit()

    @Slot(str, int)
    def useLocal(self, scheme: str, port: int) -> None:
        set_form(self._net_vars["network.mode"], "manual")
        set_form(self._net_vars["network.proxy_enabled"], True)
        set_form(self._net_vars["network.proxy_scheme"], scheme)
        set_form(self._net_vars["network.proxy_host"], "127.0.0.1")
        set_form(self._net_vars["network.proxy_port"], str(port))
        self._net_situation_var.set("custom")
        self.say(t("advanced_settings.filled_in_click_test_then_save"))

    # ── saving, testing ───────────────────────────────────────────────────────
    def collect(self) -> dict[str, object]:
        """Every form variable, ready for the settings."""
        out: dict[str, object] = {}
        for key, var in self._net_vars.items():
            v = var.get()
            out[key] = bool(v) if isinstance(net.DEFAULTS[key], bool) else v
        return out

    @Slot()
    def save(self) -> None:
        values = self.collect()
        if self._net_situation_var.get() == "custom" or values.get("network.mode") == "manual":
            values["network.mode"] = (
                "manual" if values.get("network.proxy_port") else values.get("network.mode")
            )
            values["network.proxy_enabled"] = values["network.mode"] == "manual"
        ok = update(values)
        self.refresh_now()
        self.say("Saved." if ok else "Save failed.", "ok" if ok else "bad")

    @Slot()
    def test(self) -> None:
        """Try the form's values (not the saved ones), so they can be checked first."""
        cfg: dict[str, Any] = dict(net.DEFAULTS)
        cfg.update(self.collect())
        self.say(t("advanced_settings.testing"))
        tasks.submit(lambda: net.test(cfg=cfg), on_done=self._tested, name="NetTest")

    def _tested(self, result: tuple[bool, str]) -> None:
        ok, msg = result
        self.say(
            ("Connection OK: " + msg) if ok else ("Connection failed: " + msg),
            "ok" if ok else "bad",
        )

    @Slot()
    def resetAll(self) -> None:
        if not dialogs.askyesno(
            t("advanced_settings.reset_networking"),
            t("advanced_settings.reset_every_networking_setting_to_its_default"),
        ):
            return
        net.reset_all()
        self._applying = True
        try:
            for key, default in net.DEFAULTS.items():
                set_form(self._net_vars[key], default)
        finally:
            self._applying = False
        self._net_situation_var.set(situation_of(net.get()))
        self.say(t("advanced_settings.all_networking_settings_reset_to_defaults_and"), "ok")

    @Slot()
    def chooseCertificate(self) -> None:
        path = dialogs.ask_open("any", title=t("advanced_settings.extra_certificate_file_pem"))
        if path:
            self._net_vars["network.extra_ca"].set(path)
