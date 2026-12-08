"""gui/pages/social/youtube/pages.py - the settings' own pages: re-encoding, sound
only, subtitles and metadata, SponsorBlock, playlists, and the network options.
Each owns its settings (1.4's names) and hands back a plain core.ops.youtube value."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from core.i18n import t, t_or
from core.ops import youtube as yto
from gui.kit.var import BooleanVar, IntVar, StringVar
from gui.kit.widgets import ChoiceBox
from gui.pages.social.youtube.shared import X264_PRESETS


class _Part(QObject):
    """A page whose settings the QML reads as ``part.v.<name>``."""

    page_part = True

    def _g_vars(self) -> dict[str, QObject]:
        return {n: v for n, v in vars(self).items() if isinstance(v, QObject)}

    v = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]


class EncodePage(_Part):
    """Re-encoding after the download: codecs, container, preset, size, quality
    (CRF) and the sound's bitrate and sample rate."""

    AUDIO_CODECS = ("aac", "libmp3lame", "flac", "libopus", "libvorbis", "copy")
    CONTAINERS = ("mp4", "mkv", "webm", "mov")
    RATES = ("320k", "256k", "192k", "128k", "96k", "64k")
    SAMPLE_RATES = ("48000", "44100", "22050")

    def __init__(self) -> None:
        super().__init__()
        self.vcodec = StringVar("libx264")
        self.acodec = StringVar("aac")
        self.container = StringVar("mp4")
        self.preset = StringVar("fast")
        sizes = {r: r.value.replace("x", "×") for r in yto.Resolution}
        sizes |= {
            yto.Resolution.ORIGINAL: t_or("youtube.original", "Original"),
            yto.Resolution.CUSTOM: t("smart_reframe.custom"),
        }
        self.res = ChoiceBox(sizes, yto.Resolution.ORIGINAL)
        self.custom_size = StringVar("1280×720")
        self.crf = IntVar(18)
        self._crf_typed = StringVar("18")
        self.abitrate = StringVar("192k")
        self.sample_rate = StringVar("48000")
        self.crf.trace_add("write", lambda *_: self._crf_typed.set(str(self.crf.get())))

    def _g_choices(self) -> dict[str, list[str]]:
        return {
            "vcodecs": list(yto.VIDEO_CODECS),
            "acodecs": list(self.AUDIO_CODECS),
            "containers": list(self.CONTAINERS),
            "presets": list(X264_PRESETS),
            "rates": list(self.RATES),
            "sampleRates": list(self.SAMPLE_RATES),
        }

    def _g_custom(self) -> str:
        return t("smart_reframe.custom")

    choices = Property("QVariantMap", _g_choices, constant=True)  # type: ignore[assignment]
    customLabel = Property(str, _g_custom, constant=True)  # type: ignore[assignment]

    @Slot()
    def crf_entered(self) -> None:
        """The CRF typed in its box (Enter)."""
        try:
            self.crf.set(max(0, min(51, int(self._crf_typed.get() or 18))))
        except ValueError:
            self._crf_typed.set(str(self.crf.get()))

    def custom(self) -> bool:
        return self.res.value is yto.Resolution.CUSTOM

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


class AudioPage(_Part):
    """Sound only: the format, yt-dlp's quality, the cover picture and tags."""

    FORMATS = ("mp3", "aac", "flac", "opus", "wav", "m4a")

    def __init__(self) -> None:
        super().__init__()
        self.format = StringVar("mp3")
        self.quality = StringVar(t("youtube.0_best"))
        self.thumbnail = BooleanVar(True)
        self.metadata = BooleanVar(True)

    def _g_choices(self) -> dict[str, list[str]]:
        qualities = [
            t("youtube.0_best"),
            "2",
            "4",
            t("youtube.5_medium"),
            "7",
            t("youtube.9_worst"),
        ]
        return {"formats": list(self.FORMATS), "qualities": qualities}

    choices = Property("QVariantMap", _g_choices, constant=True)  # type: ignore[assignment]

    def value(self) -> yto.Sound:
        return yto.Sound(
            format=self.format.get(),
            quality=self.quality.get().split()[0],
            thumbnail=self.thumbnail.get(),
            metadata=self.metadata.get(),
        )


class SubsPage(_Part):
    """Subtitles (language, format, embedded or burned in) and the metadata and
    chapters written into the file."""

    langsChanged = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.download = BooleanVar(False)
        self.lang = StringVar("en")
        self.auto = BooleanVar(False)
        self.format = StringVar("srt")
        self.embed = BooleanVar(False)
        self.burn = BooleanVar(False)
        self.chapters = BooleanVar(True)
        self.tags = BooleanVar(True)
        self._langs = ["en", "es", "fr", "de", "ja", "zh", "pt", "ar"]

    def _g_langs(self) -> list[str]:
        return self._langs

    languages = Property("QVariantList", _g_langs, notify=langsChanged)  # type: ignore[assignment]

    def show_languages(self, info: dict[str, Any]) -> None:
        """The languages a fetched video has subtitles in ("(auto) xx" for the
        automatic ones); English when it has its own."""
        manual: set[str] = set(info.get("subtitles") or {})
        auto: set[str] = set(info.get("automatic_captions") or {})
        labeled = [lang if lang in manual else f"(auto) {lang}" for lang in sorted(manual | auto)]
        if labeled:
            self._langs = labeled
            self.langsChanged.emit()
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


def _segments() -> list[tuple[str, str]]:
    """SponsorBlock's segment types (key, label) - the sponsor reads are skipped first."""
    return [
        ("sponsor", t_or("youtube.segment_sponsor", "Sponsor")),
        ("intro", t_or("youtube.segment_intro", "Intro")),
        ("outro", t_or("youtube.segment_outro", "Outro")),
        ("selfpromo", t_or("youtube.segment_selfpromo", "Self-promo")),
        ("interaction", t("youtube.interaction_reminder")),
        ("preview", t("youtube.preview_recap")),
        ("music_offtopic", t("youtube.non_music_section")),
    ]


class SponsorPage(_Part):
    """Which SponsorBlock segments to skip, and whether they're cut or marked."""

    def __init__(self) -> None:
        super().__init__()
        self.segments: dict[str, BooleanVar] = {
            key: BooleanVar(key == "sponsor") for key, _label in _segments()
        }
        self.action = StringVar("remove")

    def _g_segments(self) -> list[dict[str, Any]]:
        return [{"text": label, "var": self.segments[key]} for key, label in _segments()]

    segmentList = Property("QVariantList", _g_segments, constant=True)  # type: ignore[assignment]


class NetworkPage(_Part):
    """The site login, rate limit, proxy, aria2c and the person's own yt-dlp arguments."""

    def __init__(self) -> None:
        super().__init__()
        self.username = StringVar()
        self.password = StringVar()
        self.rate_limit = StringVar()
        self.proxy = StringVar()
        self.aria2c = BooleanVar(False)
        self.custom = StringVar()


class PlaylistPage(_Part):
    """Which videos of a playlist, and whether those downloaded before are skipped
    (so a playlist downloaded again only brings what is new).  Both apply to
    playlists and the batch queue; a single video asked for is always downloaded."""

    checked = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.items = StringVar()
        self.skip_before = BooleanVar(False)
        self._ok = True
        self.items.trace_add("write", lambda *_: self._check())

    def _g_ok(self) -> bool:
        return self._ok

    readable = Property(bool, _g_ok, notify=checked)  # type: ignore[assignment]

    def _check(self) -> None:
        """The hint turns red while the list can't be read."""
        try:
            yto.playlist_items(self.items.get())
        except ValueError:
            self._ok = False
        else:
            self._ok = True
        self.checked.emit()

    def apply(self, options: yto.Options) -> yto.Options:
        """*options* with this page's choices.  ValueError (a sentence) when the
        list of videos can't be read."""
        archive = yto.archive_file() if self.skip_before.get() else ""
        return replace(options, items=yto.playlist_items(self.items.get()), archive=archive)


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
