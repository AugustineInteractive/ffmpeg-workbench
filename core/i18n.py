"""
core/i18n.py  -  Internationalisation engine for FFmpeg Workbench

Usage:
    from core.i18n import t, init, get_language, set_language, LANGUAGE_NAMES

    t("cat.cutting")       -> translated category string
    t("tab.crossfader")    -> translated tab name
    t("misc.queue_busy", n=3) -> formatted string with substitution

Call init() once at application startup (before any widgets are created).
Language is persisted in settings.json under the "language" key.
An empty string or missing key triggers auto-detection from the OS locale.
"""

import json
import locale as _locale
import logging
import os
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

logger = logging.getLogger("crossfader.i18n")

# ── Paths ─────────────────────────────────────────────────────────────────────
_LOCALE_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "locale",
)

# ── Supported language catalogue ──────────────────────────────────────────────
SUPPORTED_LANGUAGES: list[str] = [
    "en_US",
    "en_GB",
    "zh_CN",
    "hi_IN",
    "es_ES",
    "ar_MSA",
    "fr_FR",
    "bn_BD",
    "pt_BR",
    "id_ID",
    "ur_PK",
    "ru_RU",
    "de_DE",
    "ja_JP",
    "pcm_NG",
    "vi_VN",
    "ko_KR",
    "it_IT",
    "tr_TR",
    "pl_PL",
    "nl_NL",
    "th_TH",
    "fa_IR",
    "sw_KE",
    "tl_PH",
    "uk_UA",
    "ro_RO",
    "ms_MY",
    "zh_TW",
    "cs_CZ",
    "el_GR",
    "hu_HU",
    "te_IN",
    "sv_SE",
    "nb_NO",
    "da_DK",
    "fi_FI",
    "he_IL",
    "ca_ES",
]

# Display names shown in the language selector
LANGUAGE_NAMES: dict[str, str] = {
    "en_US": "English (US)",
    "en_GB": "English (British)",
    "zh_CN": "中文 (普通话)",
    "hi_IN": "हिन्दी",
    "es_ES": "Español",
    "ar_MSA": "العربية",
    "fr_FR": "Français",
    "bn_BD": "বাংলা",
    "pt_BR": "Português (Brasil)",
    "id_ID": "Bahasa Indonesia",
    "ur_PK": "اردو",
    "ru_RU": "Русский",
    "de_DE": "Deutsch",
    "ja_JP": "日本語",
    "pcm_NG": "Nigerian Pidgin",
    "vi_VN": "Tiếng Việt",
    "ko_KR": "한국어",
    "it_IT": "Italiano",
    "tr_TR": "Türkçe",
    "pl_PL": "Polski",
    "nl_NL": "Nederlands",
    "th_TH": "ภาษาไทย",
    "fa_IR": "فارسی",
    "sw_KE": "Kiswahili",
    "tl_PH": "Filipino",
    "uk_UA": "Українська",
    "ro_RO": "Română",
    "ms_MY": "Bahasa Melayu",
    "zh_TW": "中文 (繁體)",
    "cs_CZ": "Čeština",
    "el_GR": "Ελληνικά",
    "hu_HU": "Magyar",
    "te_IN": "తెలుగు",
    "sv_SE": "Svenska",
    "nb_NO": "Norsk bokmål",
    "da_DK": "Dansk",
    "fi_FI": "Suomi",
    "he_IL": "עברית",
    "ca_ES": "Català",
}

# RTL languages
RTL_LANGUAGES: set[str] = {"ar_MSA", "ur_PK", "fa_IR", "he_IL"}

# ── OS locale → our language code ─────────────────────────────────────────────
_OS_MAP: dict[str, str] = {
    "en_US": "en_US",
    "en_AU": "en_GB",
    "en_CA": "en_GB",
    "en_GB": "en_GB",
    "en_NZ": "en_GB",
    "en_IE": "en_GB",
    "zh_CN": "zh_CN",
    "zh_SG": "zh_CN",
    "zh_TW": "zh_TW",
    "zh_HK": "zh_TW",
    "zh_MO": "zh_TW",
    "hi_IN": "hi_IN",
    "es_ES": "es_ES",
    "es_MX": "es_ES",
    "es_AR": "es_ES",
    "es_CO": "es_ES",
    "es_CL": "es_ES",
    "es_PE": "es_ES",
    "ar_SA": "ar_MSA",
    "ar_EG": "ar_MSA",
    "ar_AE": "ar_MSA",
    "ar_IQ": "ar_MSA",
    "ar_MA": "ar_MSA",
    "ar_DZ": "ar_MSA",
    "fr_FR": "fr_FR",
    "fr_CA": "fr_FR",
    "fr_BE": "fr_FR",
    "fr_CH": "fr_FR",
    "bn_BD": "bn_BD",
    "bn_IN": "bn_BD",
    "pt_BR": "pt_BR",
    "pt_PT": "pt_BR",
    "id_ID": "id_ID",
    "ur_PK": "ur_PK",
    "ru_RU": "ru_RU",
    "ru_UA": "ru_RU",
    "de_DE": "de_DE",
    "de_AT": "de_DE",
    "de_CH": "de_DE",
    "ja_JP": "ja_JP",
    "vi_VN": "vi_VN",
    "ko_KR": "ko_KR",
    "it_IT": "it_IT",
    "it_CH": "it_IT",
    "tr_TR": "tr_TR",
    "pl_PL": "pl_PL",
    "nl_NL": "nl_NL",
    "nl_BE": "nl_NL",
    "th_TH": "th_TH",
    "fa_IR": "fa_IR",
    "sw_KE": "sw_KE",
    "sw_TZ": "sw_KE",
    "tl_PH": "tl_PH",
    "uk_UA": "uk_UA",
    "ro_RO": "ro_RO",
    "ms_MY": "ms_MY",
    "ms_SG": "ms_MY",
    "cs_CZ": "cs_CZ",
    "el_GR": "el_GR",
    "hu_HU": "hu_HU",
    "el_CY": "el_GR",
    "te_IN": "te_IN",
    "sv_SE": "sv_SE",
    "sv_FI": "sv_SE",
    "nb_NO": "nb_NO",
    "nb": "nb_NO",
    "no_NO": "nb_NO",
    "nn_NO": "nb_NO",
    "da_DK": "da_DK",
    "fi_FI": "fi_FI",
    "he_IL": "he_IL",
    "iw_IL": "he_IL",
    "ca_ES": "ca_ES",
    "ca_AD": "ca_ES",
}


# ── Runtime state ─────────────────────────────────────────────────────────────
@dataclass
class _State:
    """This module's state: set as the program runs (one object, no globals)."""

    strings: dict[str, str] = field(default_factory=dict[str, str])
    fallback: dict[str, str] = field(default_factory=dict[str, str])  # always en_US
    current: str = "en_US"


_state = _State()


# ── Private helpers ───────────────────────────────────────────────────────────


def _load_file(code: str) -> dict[str, str]:
    path = os.path.join(_LOCALE_DIR, f"{code}.json")
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
                # Strip _meta key - not a translation string
                data.pop("_meta", None)
                return data
        except (OSError, ValueError) as exc:
            logger.debug("_load_file: best-effort step failed", exc_info=True)
            print(f"[i18n] Failed to load {path}: {exc}")
    return {}


def detect_system_language() -> str:
    """Return the best-matching supported language code for the current OS locale."""
    try:
        sys_loc = _locale.getdefaultlocale()[0] or "en_US"
        if sys_loc in _OS_MAP:
            return _OS_MAP[sys_loc]
        # Language-prefix fallback: "fr" → first fr_XX match
        prefix = sys_loc.split("_")[0]
        for key, val in _OS_MAP.items():
            if key.startswith(prefix + "_"):
                return val
    except (ValueError, AttributeError):
        logger.debug("detect_system_language: best-effort step failed", exc_info=True)
    return "en_US"


# ── Public API ────────────────────────────────────────────────────────────────


def get_language() -> str:
    """Return the currently active language code."""
    return _state.current


def is_rtl() -> bool:
    """Return True if the current language is right-to-left."""
    return _state.current in RTL_LANGUAGES


def _load_fragments(code: str) -> dict[str, str]:
    """Extra strings from locale/fragments/*.json (en_US) or
    locale/fragments/<code>/*.json, merged in file-name order."""
    folder = (
        os.path.join(_LOCALE_DIR, "fragments")
        if code == "en_US"
        else os.path.join(_LOCALE_DIR, "fragments", code)
    )
    merged: dict[str, str] = {}
    if os.path.isdir(folder):
        for name in sorted(os.listdir(folder)):
            if name.endswith(".json"):
                try:
                    with open(os.path.join(folder, name), encoding="utf-8") as fh:
                        data = json.load(fh)
                    data.pop("_meta", None)
                    merged.update({k: v for k, v in data.items() if isinstance(v, str)})
                except (OSError, ValueError) as exc:
                    logger.debug("_load_fragments: best-effort step failed", exc_info=True)
                    print(f"[i18n] Failed to load fragment {name}: {exc}")
    return merged


def load_language(code: str) -> None:
    """Load *code* as the active language (call this before building any UI)."""

    # Always keep en_US (plus any string fragments) as the fallback baseline
    if not _state.fallback:
        _state.fallback = {**_load_fragments("en_US"), **_load_file("en_US")}

    if code == "en_US":
        _state.strings = dict(_state.fallback)
    else:
        data = {**_load_fragments(code), **_load_file(code)}
        # Merge: en_US fills any missing keys
        _state.strings = {**_state.fallback, **data}

    _state.current = code


def set_language(code: str) -> None:
    """Persist *code* to settings and reload. Takes effect immediately for
    any t() calls made after this point; existing widgets are not updated
    (a restart is required to re-build all widgets in the new language)."""
    from core import settings

    settings.LANGUAGE.set(code)
    load_language(code)


def init() -> None:
    """Initialise i18n at app startup.  Call once before any widgets are built.

    Priority order:
      1. User-saved language in settings.json
      2. OS system locale
      3. Fallback: en_US
    """
    from core import settings  # here, not at the top: settings is imported by i18n's users

    saved = settings.LANGUAGE.get()

    if saved and saved in SUPPORTED_LANGUAGES:
        load_language(saved)
    else:
        detected = detect_system_language()
        load_language(detected)
        # Persist detected language so the user can see/change it in settings
        settings.LANGUAGE.set(detected)


def t(key: str, **kwargs: object) -> str:
    """Return the translated string for *key*.

    Falls back to en_US, then to the bare key if nothing is found.
    Supports Python str.format() substitution via keyword arguments:
        t("misc.queue_busy", n=3)  ->  "Queue: 3 jobs"
    """
    if not _state.fallback:  # nothing loaded yet (the command line, a test): English
        load_language(_state.current)
    text: str = _state.strings.get(key) or _state.fallback.get(key) or key
    if kwargs:
        try:
            text = text.format(**kwargs)
        except (KeyError, IndexError, ValueError, AttributeError, TypeError):
            logger.debug("t: best-effort step failed", exc_info=True)
    return text


def english_of(text: str) -> str:
    """The English of *text* as shown in the current language (looked up in the
    language files); *text* itself when it isn't one of their strings (a name,
    a codec, a number) or is English already."""
    if not _state.fallback:
        load_language(_state.current)
    cache = _reverse()
    if text in cache.english:
        return text
    found = cache.of.get(text)
    return _state.fallback.get(found, text) if found else text


@dataclass
class _Reverse:
    """Shown text -> its key, for the language loaded now (made once per language)."""

    of: dict[str, str] = field(default_factory=dict[str, str])
    english: set[str] = field(default_factory=set[str])
    language: str = ""
    size: int = -1
    ident: int = 0


_reverse_cache = _Reverse()


def _reverse() -> _Reverse:
    cache = _reverse_cache
    now = (_state.current, len(_state.strings), id(_state.strings))
    if (cache.language, cache.size, cache.ident) != now:
        cache.of = {}
        for key in sorted(_state.strings):  # the same answer every time for a shared text
            cache.of.setdefault(_state.strings[key], key)
        cache.english = set(_state.fallback.values())
        cache.language, cache.size, cache.ident = now
    return cache


def t_or(key: str, fallback: str) -> str:
    """``t(key)``, or *fallback* (English) while the key has no translation yet."""
    text = t(key)
    return fallback if text == key else text


#: every Labels / Choices made so far (scripts/harvest_strings.py lists their English);
#: each has .prefix and .english ({code: English})
ALL_LABELS: list[Any] = []
V = TypeVar("V")
K = TypeVar("K", bound=str)  # a code: plain text, or a StrEnum member


class Labels(Mapping[K, str], Generic[K]):
    """On-screen names for a set of choices: ``code -> label``, each label read
    in the current language when it's used (key ``prefix.code``; the English
    written here is the fallback, and what ``scripts/harvest_strings.py`` puts
    in en_US.json).  Works like the dict it replaces - ``.values()`` fill a
    drop-down, and :meth:`code_of` turns the shown label back into its code,
    so nothing compares English text."""

    def __init__(self, prefix: str, english: Mapping[K, str]) -> None:
        self.prefix = prefix
        self.english: dict[K, str] = dict(english)
        ALL_LABELS.append(self)  # for scripts/harvest_strings.py and the tests

    def __getitem__(self, code: K) -> str:
        return t_or(f"{self.prefix}.{code}", self.english[code])

    def __iter__(self) -> Iterator[K]:
        return iter(self.english)

    def __len__(self) -> int:
        return len(self.english)

    def shown_codes(self) -> dict[str, str]:
        """Each choice's label now (and its English) -> its code."""
        out = {self.english[c]: str(c) for c in self.english}
        out.update({self[c]: str(c) for c in self.english})
        return out

    def code_of(self, label: str, default: str = "") -> str:
        """The code shown as *label* (in this language, or in English)."""
        for code in self.english:
            if self[code] == label or self.english[code] == label:
                return str(code)
        return default


class Choices(Mapping[str, V], Generic[V]):
    """A table keyed by on-screen label (``"Bottom right": data``), the labels
    read in the current language: iterating gives the translated labels (to
    fill a drop-down), and a lookup takes the translated label - or the
    English one, for code and old settings that still use it.  Keys are
    ``prefix.<english as a slug>``."""

    def __init__(self, prefix: str, by_english: Mapping[str, V]) -> None:
        self.prefix = prefix
        self._data = dict(by_english)
        self.english: dict[str, str] = {}  # code -> English, for the harvest
        self._code: dict[str, str] = {}  # English -> code
        for text in self._data:
            base = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:40] or "item"
            code, n = base, 2
            while code in self.english:
                code, n = f"{base}_{n}", n + 1
            self.english[code] = text
            self._code[text] = code
        ALL_LABELS.append(self)

    def shown_codes(self) -> dict[str, str]:
        """Each entry's label now (and its English) -> its code."""
        out = {e: c for e, c in self._code.items()}
        out.update({self.label(e): c for e, c in self._code.items()})
        return out

    def label(self, english: str) -> str:
        """How the entry written as *english* shows now."""
        return t_or(f"{self.prefix}.{self._code[english]}", english)

    def __iter__(self) -> Iterator[str]:
        return (self.label(e) for e in self._data)

    def __len__(self) -> int:
        return len(self._data)

    def __getitem__(self, label: str) -> V:
        if label in self._data:
            return self._data[label]
        for text, value in self._data.items():
            if self.label(text) == label:
                return value
        raise KeyError(label)
