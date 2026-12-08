"""
core/ops/youtube.py - the commands of the Video Downloader (gui/pages/social/youtube/):
yt-dlp's (fetch, download, record, subtitles) and FFmpeg's (re-encode after
download, the thumbnail).

Values in, arguments out.  Every yt-dlp command starts with core.ytdlp.base_argv:
the bundled JS runtime, FFmpeg's folder and the app's network route for the URL.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Any
from urllib.parse import parse_qs, urlsplit

from core import APP_NAME
from core import ffmpeg as ff
from core.filters import subtitles_filter
from core.ytdlp import base_argv

VIDEO_CODECS = ["libx264", "libx265", "libsvtav1", "libvpx-vp9", "prores_ks", "copy"]


# ── yt-dlp ───────────────────────────────────────────────────────────────────


def check_route(ytdlp: str, url: str) -> None:
    """Raise OSError (a sentence) now if *url* can't be reached the way the app is set up."""
    base_argv(ytdlp, url=url)


BEST = "bv*+ba/b"  # the best video with the best sound (or the best single file)

_H264 = "[vcodec~='^(avc|h264)']"
_AAC = "[acodec~='^(mp4a|aac)']"


def share_format(max_height: int = 0) -> str:
    """The default download: H.264 video with AAC sound, the pair every site,
    phone and editor takes.  YouTube's best is usually AV1 or VP9 with Opus,
    which X/Twitter (and older phones and TVs) refuse.  A site without H.264
    gets its best instead.  *max_height*: no taller than this (0: any)."""
    h = f"[height<={max_height}]" if max_height else ""
    return "/".join(
        (
            f"bv*{_H264}{h}+ba{_AAC}",
            f"b{_H264}{_AAC}{h}",
            f"bv*{_H264}{h}+ba",
            f"bv*{h}+ba",
            f"b{h}",
        )
    )


SHARE = share_format()


def with_audio(format_id: str, vcodec: str) -> str:
    """Video-only format *format_id* with sound added: AAC next to H.264 (so
    the file stays shareable), else the best sound."""
    if vcodec.startswith(("avc", "h264")):
        return f"{format_id}+ba{_AAC}/{format_id}+ba/b"
    return f"{format_id}+ba/b"


def sound_only(info: Mapping[str, Any]) -> bool:
    """True when nothing a fetched link offers has a picture (a podcast, a music
    site): yt-dlp marks such formats with vcodec 'none'. Unknown counts as a picture."""
    formats = info.get("formats") or [info]
    return all(
        f.get("vcodec") == "none" and not f.get("height") and not f.get("width") for f in formats
    )


# ── Links ────────────────────────────────────────────────────────────────────

#: the sites a pasted link is recognised from (yt-dlp reads many more; these are
#: the ones people paste most)
VIDEO_SITES = (
    "youtube.com",
    "youtu.be",
    "youtube-nocookie.com",
    "vimeo.com",
    "twitch.tv",
    "twitter.com",
    "x.com",
    "tiktok.com",
)


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def _on(host: str, site: str) -> bool:
    return host == site or host.endswith("." + site)


def site_link(text: str) -> str | None:
    """*text* if it is a link to a page on one of :data:`VIDEO_SITES` (the
    https:// added when it was left off), else None."""
    s = text.strip()
    if not s or any(c.isspace() for c in s):
        return None
    if "://" not in s:
        s = "https://" + s
    try:
        parts = urlsplit(s)
    except ValueError:
        return None
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or len(parts.path.strip("/")) == 0:
        return None
    return s if any(_on(host, site) for site in VIDEO_SITES) else None


def is_one_video(url: str) -> bool:
    """Does *url* point at one video (not a playlist, channel or profile, which
    would download many, nor a live channel)?"""
    parts = urlsplit(url)
    host, path = _host(url), parts.path
    if _on(host, "youtu.be"):
        return bool(path.strip("/"))
    if _on(host, "youtube.com") or _on(host, "youtube-nocookie.com"):
        if path.rstrip("/") == "/watch":
            return bool(parse_qs(parts.query).get("v"))
        return path.startswith(("/shorts/", "/live/", "/embed/", "/v/"))
    if _on(host, "twitter.com") or _on(host, "x.com"):
        return "/status/" in path
    if _on(host, "tiktok.com"):
        return "/video/" in path or host in ("vm.tiktok.com", "vt.tiktok.com")
    if _on(host, "vimeo.com"):
        return path.strip("/").split("/")[-1].isdigit()
    if _on(host, "twitch.tv"):
        return "/videos/" in path or "/clip/" in path or host == "clips.twitch.tv"
    return False


def playlist_arg(playlist: bool) -> str:
    """The whole playlist, or just the one video the link points at."""
    return "--yes-playlist" if playlist else "--no-playlist"


def output_args(out: str, url: str) -> list[str]:
    """Where to save (*out*: a path or an output template), then what."""
    return ["-o", out, url]


def stream_url_argv(ytdlp: str, url: str, *, playlist: bool) -> list[str]:
    """Ask for a playable stream URL (up to 720p), for the preview."""
    fmt = "best[height<=720][ext=mp4]/best[height<=720]/best"
    return [*base_argv(ytdlp, url=url), playlist_arg(playlist), "-g", "-f", fmt, url]


def live_record_argv(ytdlp: str, url: str, out_template: str) -> list[str]:
    return [*base_argv(ytdlp, url=url), "-f", "best", "--live-from-start", "-o", out_template, url]


def title_argv(ytdlp: str, url: str) -> list[str]:
    return [*base_argv(ytdlp, url=url), "--no-playlist", "--get-title", url]


def download_argv(ytdlp: str, url: str, fmt: str, container: str, *, playlist: bool) -> list[str]:
    """The download (format *fmt*, merged into *container*), without the output and URL.
    A download that comes as one file is remuxed into *container* too, so the
    file is always what was asked for."""
    return [
        *base_argv(ytdlp, url=url),
        playlist_arg(playlist),
        "-f",
        fmt,
        "--merge-output-format",
        container,
        "--remux-video",
        container,
        "--no-overwrites",
    ]


def audio_argv(
    ytdlp: str,
    url: str,
    audio_format: str,
    quality: str,
    *,
    playlist: bool,
    thumbnail: bool = False,
    metadata: bool = False,
) -> list[str]:
    """Sound only, converted to *audio_format* (cover picture and tags embedded
    when asked), without the output and URL."""
    head = [
        *base_argv(ytdlp, url=url),
        playlist_arg(playlist),
        "-x",
        "--audio-format",
        audio_format,
    ]
    extras = ["--embed-thumbnail"] * thumbnail + ["--add-metadata"] * metadata
    return [*head, "--audio-quality", quality, "--no-overwrites", *extras]


def subtitle_args(lang: str, fmt: str, *, auto: bool, embed: bool) -> list[str]:
    args = ["--write-sub", "--sub-lang", lang, "--sub-format", fmt]
    args += ["--write-auto-sub"] if auto else []
    return args + (["--embed-subs"] if embed else [])


def subtitles_only_argv(
    ytdlp: str, url: str, lang: str, fmt: str, out_base: str, *, playlist: bool, auto: bool = False
) -> list[str]:
    """Only the subtitles (the automatic ones too when *auto*), to *out_base*.<lang>.<fmt>."""
    head = [*base_argv(ytdlp, url=""), playlist_arg(playlist), "--write-sub", "--skip-download"]
    head += ["--write-auto-sub"] if auto else []
    return [*head, "--sub-lang", lang, "--sub-format", fmt, *output_args(out_base, url)]


def section_args(start: float, end: float) -> list[str]:
    """Only this part of the video (cut exactly)."""
    return ["--download-sections", f"*{start:.3f}-{end:.3f}", "--force-keyframes-at-cuts"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Options:
    """The tab's own yt-dlp options (empty: not used)."""

    username: str = ""
    password: str = ""
    rate_limit: str = ""
    proxy: str = ""
    aria2c: bool = False
    chapters: bool = False
    metadata: bool = False
    sponsorblock: tuple[str, ...] = ()
    sponsorblock_mark: bool = True  # mark the segments as chapters (else cut them)
    custom: str = ""  # typed by the person, shell-style
    items: str = ""  # playlists: only these (``playlist_items``)
    archive: str = ""  # playlists: a file of the videos downloaded before, skipped


def common_args(o: Options) -> list[str]:
    import shlex

    args: list[str] = []
    args += ["--username", o.username] if o.username else []
    args += ["--password", o.password] if o.password else []
    args += ["--rate-limit", o.rate_limit] if o.rate_limit else []
    args += ["--proxy", o.proxy] if o.proxy else []
    if o.aria2c:
        args += ["--downloader", "aria2c", "--downloader-args", "aria2c:-x 16 -s 16 -k 1M"]
    args += ["--embed-chapters"] if o.chapters else []
    args += ["--embed-metadata"] if o.metadata else []
    if o.sponsorblock:
        action = "--sponsorblock-mark" if o.sponsorblock_mark else "--sponsorblock-remove"
        args += [action, ",".join(o.sponsorblock)]
    args += ["--playlist-items", o.items] if o.items else []
    args += ["--download-archive", o.archive] if o.archive else []
    return args + (shlex.split(o.custom) if o.custom else [])


_ITEMS = re.compile(r"\d+(-\d+)?(,\d+(-\d+)?)*")


def playlist_items(text: str) -> str:
    """Which videos of a playlist, as typed ("1-10, 15, 20-25"; counted from 1)
    -> yt-dlp's spelling ("1-10,15,20-25"); "" for all of them.  ValueError (a
    sentence) when it can't be read."""
    items = re.sub(r"\s*([-,])\s*", r"\1", text.strip())
    if not items:
        return ""
    if (
        not _ITEMS.fullmatch(items)
        or any(int(a) > int(b) for a, b in re.findall(r"(\d+)-(\d+)", items))
        or "0" in re.split(r"[-,]", items)
    ):
        raise ValueError(
            f'"{text.strip()}" isn\'t a list of playlist videos: use numbers and ranges '
            "counted from 1, such as 1-10, 15, 20-25."
        )
    return items


#: the list of videos downloaded before (in the app's data folder)
ARCHIVE_NAME = "downloaded_before.txt"


def archive_file() -> str:
    """Where "Skip videos downloaded before" keeps its list."""
    from core.paths import data_dir

    return os.path.join(data_dir(), ARCHIVE_NAME)


class Mode(StrEnum):
    """How a download is made: copied as the site has it, re-encoded after, or sound only."""

    COPY = "copy"
    ENCODE = "encode"
    AUDIO = "audio"


@dataclass(frozen=True, slots=True, kw_only=True)
class Sound:
    """Sound only: its format, yt-dlp's quality (0 best - 9 worst), and whether the
    cover picture and tags go in."""

    format: str
    quality: str
    thumbnail: bool
    metadata: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Subtitles:
    """The subtitles to download with the video (*burn*: into the picture, when re-encoding)."""

    lang: str
    format: str
    auto: bool
    embed: bool
    burn: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Request:
    """Everything the downloader's settings say about one download."""

    mode: Mode
    fmt: str  # the chosen quality row's yt-dlp format (copying)
    container: str
    playlist: bool
    sound: Sound
    subtitles: Subtitles | None  # None: not downloaded
    options: Options
    section: tuple[float, float] | None  # only this part (seconds)
    encode: Encode


def sound_path(out: str, audio_format: str) -> str:
    """Where sound only is saved: *out* with the sound format's extension."""
    return os.path.splitext(out)[0] + "." + audio_format


def single_argv(ytdlp: str, url: str, r: Request, out: str) -> list[str]:
    """The yt-dlp command for one download to *out* - for re-encoding, the best
    quality as MKV (*out* a file FFmpeg encodes afterwards).  The playlist
    choices (which items, skipping ones downloaded before) apply to playlists
    only: one video asked for is always downloaded."""
    if not r.playlist:
        r = replace(r, options=replace(r.options, items="", archive=""))
    if r.mode is Mode.AUDIO:
        s = r.sound
        cmd = audio_argv(
            ytdlp, url, s.format, s.quality, playlist=r.playlist, thumbnail=s.thumbnail,
            metadata=s.metadata,
        )  # fmt: skip
    elif r.mode is Mode.ENCODE:
        cmd = download_argv(ytdlp, url, BEST, "mkv", playlist=r.playlist)
    else:
        cmd = download_argv(ytdlp, url, r.fmt, r.container, playlist=r.playlist)
        if r.subtitles is not None:
            sub = r.subtitles
            cmd += subtitle_args(sub.lang, sub.format, auto=sub.auto, embed=sub.embed)
    cmd += common_args(r.options)
    cmd += section_args(*r.section) if r.section else []
    return cmd + output_args(out, url)


def batch_argv(
    ytdlp: str, url: str, save_as: str, sound: Sound, options: Options, *, audio: bool
) -> list[str]:
    """A queued link's command, without the output: a video in the *save_as*
    container (the shareable format), or - *audio* - sound only as *save_as*,
    with *sound*'s quality, cover picture and tags."""
    if audio:
        cmd = audio_argv(
            ytdlp, url, save_as, sound.quality, playlist=True, thumbnail=sound.thumbnail,
            metadata=sound.metadata,
        )  # fmt: skip
    else:
        cmd = download_argv(ytdlp, url, SHARE, save_as, playlist=True)
    return cmd + common_args(options)


# ── FFmpeg ───────────────────────────────────────────────────────────────────


def thumbnail_save_cmd(path: str) -> list[str]:
    """The thumbnail piped in, saved as JPEG or PNG by *path*'s extension."""
    jpeg = path.lower().endswith((".jpg", ".jpeg"))
    codec = ["-c:v", "mjpeg", "-q:v", "2"] if jpeg else ["-c:v", "png"]
    head = [ff.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y", "-i", "pipe:0"]
    return [*head, "-frames:v", "1", *codec, "-update", "1", path]


def thumbnail_preview_cmd(w: int, h: int) -> list[str]:
    """The thumbnail piped in, fitted into w x h (black bars), out as PNG."""
    fit = f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:-1:-1:color=black"
    head = [
        ff.ffmpeg_path(),
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        "pipe:0",
        "-frames:v",
        "1",
    ]
    return [*head, "-vf", fit, "-f", "image2pipe", "-c:v", "png", "pipe:1"]


def video_codec_args(vcodec: str, crf: int, preset: str, container: str) -> list[str]:
    """Re-encoding after download: the codec, its quality, playable 8-bit pixels."""
    by_codec = {
        "copy": ["-c:v", "copy"],
        "prores_ks": ["-c:v", "prores_ks", "-profile:v", "3"],
        "libsvtav1": ["-c:v", "libsvtav1", "-preset", "4", "-crf", str(crf)],
        "libvpx-vp9": [
            "-c:v",
            "libvpx-vp9",
            "-crf",
            str(crf),
            "-b:v",
            "0",
            "-deadline",
            "good",
            "-cpu-used",
            "2",
        ],
    }
    args = by_codec.get(vcodec, ["-c:v", vcodec, "-crf", str(crf), "-preset", preset])
    if vcodec in ("libx264", "libx265", "libsvtav1", "libvpx-vp9"):
        args = [*args, "-pix_fmt", "yuv420p"]  # 10-bit sources -> playable 8-bit
    if vcodec == "libx265" and container.lower() in ("mp4", "mov", "m4v"):
        args = [*args, "-tag:v", "hvc1"]
    return args


class Resolution(StrEnum):
    ORIGINAL = "original"
    R2160 = "3840x2160"
    R1440 = "2560x1440"
    R1080 = "1920x1080"
    R720 = "1280x720"
    R480 = "854x480"
    R360 = "640x360"
    CUSTOM = "custom"


def scale_filter(res: Resolution, custom: str) -> str | None:
    """The scale filter for a resolution choice (*custom*: the typed size)."""
    if res is Resolution.ORIGINAL:
        return None
    if res is Resolution.CUSTOM:
        parts = custom.strip().replace("×", "x").split("x")  # 1280x720 or 1280×720
        return f"scale={parts[0].strip()}:{parts[1].strip()}" if len(parts) == 2 else None
    parts = res.value.split("x")
    if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
        return f"scale={parts[0]}:{parts[1]}:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1"
    return None


def subtitle_filter(sub_path: str) -> str | None:
    if not sub_path or not os.path.isfile(sub_path):
        return None
    return subtitles_filter(sub_path)


def audio_args(acodec: str, bitrate: str, sample_rate: str) -> list[str]:
    if acodec == "copy":
        return ["-c:a", "copy"]
    args = ["-c:a", acodec]
    args += ["-b:a", bitrate] if acodec in ("aac", "libmp3lame", "libopus", "libvorbis") else []
    return args + (["-ar", sample_rate] if acodec != "flac" else [])


@dataclass(frozen=True, slots=True, kw_only=True)
class Encode:
    """Re-encoding after the download."""

    vcodec: str
    crf: int
    preset: str
    container: str
    resolution: Resolution
    custom_size: str
    acodec: str
    abitrate: str
    sample_rate: str


def encode_cmd(inp: str, out: str, e: Encode, sub_path: str = "") -> list[str]:
    """The downloaded file re-encoded to *out* (subtitles burned in when *sub_path* is given)."""
    cmd = [ff.ffmpeg_path(), "-i", inp, *video_codec_args(e.vcodec, e.crf, e.preset, e.container)]
    filters = [
        f for f in (scale_filter(e.resolution, e.custom_size), subtitle_filter(sub_path)) if f
    ]
    cmd += ["-vf", ",".join(filters)] if filters else []
    cmd += audio_args(e.acodec, e.abitrate, e.sample_rate)
    cmd += ["-movflags", "+faststart"] if e.container == "mp4" else []
    return [*cmd, out, "-y"]


def stream_preview_cmd(stream_url: str) -> list[str]:
    """Play a resolved stream in a player window (closes at the end)."""
    return [
        ff.ffplay_path(),
        "-autoexit",
        "-window_title",
        f"Video Preview - {APP_NAME}",
        stream_url,
    ]


def with_proxy(cmd: Sequence[str], proxy: str) -> list[str]:
    """*cmd* going through *proxy* instead (its last --proxy changed)."""
    out = list(cmd)
    idx = max(i for i, a in enumerate(out[:-1]) if a == "--proxy")
    out[idx + 1] = proxy
    return out
