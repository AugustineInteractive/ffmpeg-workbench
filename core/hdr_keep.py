"""
core/hdr_keep.py - HDR video stays right whatever tool re-encodes it.

Phones record HDR (HDR10, HLG, Dolby Vision) by default.  A tool that
re-encodes such a video with ordinary 8-bit settings used to write an 8-bit
file still labelled HDR: banded skies and shadows, and wrong colours on many
players and sites.  Every FFmpeg command the app runs passes through
:func:`adapt` (from ``ffmpeg.prepare_ffmpeg_cmd``), which applies one rule:

* the output codec can carry HDR (HEVC, AV1, VP9): encode in 10-bit, so the
  HDR - and its mastering / light-level information - is kept;
* otherwise (H.264, MPEG-4...): convert it to normal SDR video with proper
  tone mapping, labelled BT.709, the HDR information removed.

The mastering display colour volume and MaxCLL/MaxFALL need nothing more: FFmpeg
(9.1) hands the source's to the encoder whatever the filters, and every encoder
here writes them - in the bitstream (libx265, hevc_nvenc, hevc_vaapi, libsvtav1)
and in the container (MP4 ``mdcv``/``clli``, MKV/WebM colour elements).  libaom,
rav1e and av1_nvenc write them only in the container, and VP9 has nowhere else
to keep them (tests/test_hdr_keep.py checks each with a real HDR10 clip).
The colour tags are another matter: FFmpeg 9.1 takes the transfer and primaries
from the frames and ignores ``-color_trc`` / ``-color_primaries``, and filters
that join several pictures (hstack, xstack...) leave them unset - an HDR10
file read as SDR.  So the kept video is tagged in its filters (``setparams``).

Commands that already deal with HDR (the HDR to SDR tool, Codec, Downsizer,
Snapshot: tone mapping in their filters, or a 10-bit format already) are
left as they are, as are stream copies, audio-only jobs and anything without
an HDR video input.
"""

from __future__ import annotations

from collections.abc import Callable

#: Encoders whose codec carries HDR, and the 10-bit pixel format each takes.
TEN_BIT: dict[str, str] = {
    "libx265": "yuv420p10le",
    "libsvtav1": "yuv420p10le",
    "libaom-av1": "yuv420p10le",
    "librav1e": "yuv420p10le",
    "libvpx-vp9": "yuv420p10le",
    "hevc_nvenc": "p010le",
    "av1_nvenc": "p010le",
    "hevc_qsv": "p010le",
    "av1_qsv": "p010le",
    "hevc_amf": "p010le",
    "av1_amf": "p010le",
    "hevc_videotoolbox": "p010le",
    "hevc_vaapi": "",  # VAAPI converts in the filter chain (format=p010,hwupload)
    "av1_vaapi": "",
}
#: Encoders that keep whatever comes in (intermediate / archive codecs): left alone.
LEAVE = {
    "prores_ks",
    "prores",
    "dnxhd",
    "ffv1",
    "copy",
    "png",
    "mjpeg",
    "rawvideo",
    "gif",
    "libwebp",
}
#: Filters that show a command already handles HDR itself.
HANDLED = (
    "tonemap",
    "libplacebo",
    "zscale",
    "colorspace=",
    "setparams=color",
    "sidedata=mode=delete",
)
TEN_BIT_FORMATS = ("10le", "10be", "p010", "p016", "12le", "16le")

_SDR_TAGS = ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]


def _value(cmd: list[str], *flags: str) -> tuple[int, str] | None:
    """The last occurrence of any of *flags* and its value."""
    for i in range(len(cmd) - 2, -1, -1):
        if cmd[i] in flags:
            return i, cmd[i + 1]
    return None


def _first_video_input(cmd: list[str]) -> str | None:
    """The first file given with -i that isn't a generator or a pipe."""
    for i, arg in enumerate(cmd[:-1]):
        if arg != "-i":
            continue
        path = cmd[i + 1]
        fmt = cmd[i - 1] if i >= 2 and cmd[i - 2] == "-f" else ""
        if path in ("-", "pipe:", "pipe:0") or fmt in ("lavfi", "concat") or path.endswith(".txt"):
            continue
        return path
    return None


def adapt(cmd: list[str], is_hdr: Callable[[str], str | None]) -> list[str]:
    """*cmd* adjusted for an HDR source (see the module notes).  *is_hdr(path)*
    returns the source's transfer ("smpte2084" / "arib-std-b67") or None."""
    enc = _value(cmd, "-c:v", "-vcodec", "-codec:v")
    if enc is None or enc[1] in LEAVE or "-vn" in cmd:
        return cmd
    encoder = enc[1]
    graph = _value(cmd, "-filter_complex", "-lavfi")
    chain = _value(cmd, "-vf", "-filter:v")
    filters = (graph[1] if graph else "") + (chain[1] if chain else "")
    if any(h in filters for h in HANDLED):
        return cmd
    src = _first_video_input(cmd)
    transfer = is_hdr(src) if src else None
    if not transfer:
        return cmd
    out = list(cmd)
    pix = _value(out, "-pix_fmt")
    if encoder in TEN_BIT:
        return _keep(out, encoder, pix, chain, transfer)
    return _to_sdr(out, pix, chain, graph)


def hdr_tags(transfer: str) -> str:
    """The filter that labels frames as HDR (BT.2020 with *transfer*)."""
    return f"setparams=color_primaries=bt2020:color_trc={transfer}:colorspace=bt2020nc"


def _keep(
    cmd: list[str],
    encoder: str,
    pix: tuple[int, str] | None,
    chain: tuple[int, str] | None,
    transfer: str,
) -> list[str]:
    """Encode in 10-bit, tagged as the source is."""
    if pix and any(f in pix[1] for f in TEN_BIT_FORMATS):
        return cmd  # already 10-bit
    ten = TEN_BIT[encoder]
    if ten:
        if pix:
            cmd[pix[0] + 1] = ten
        else:
            cmd[-1:-1] = ["-pix_fmt", ten]
    if chain and "format=nv12,hwupload" in chain[1]:  # VAAPI
        cmd[chain[0] + 1] = chain[1].replace("format=nv12,hwupload", "format=p010,hwupload")
    _add_video_filter(
        cmd,
        _value(cmd, "-vf", "-filter:v"),
        _value(cmd, "-filter_complex", "-lavfi"),
        hdr_tags(transfer),
        "_hdr",
    )
    if "-color_trc" not in cmd:  # for an FFmpeg that still reads them
        cmd[-1:-1] = [
            "-color_primaries", "bt2020", "-color_trc", transfer, "-colorspace", "bt2020nc",
        ]  # fmt: skip
    return cmd


def _add_video_filter(
    cmd: list[str],
    chain: tuple[int, str] | None,
    graph: tuple[int, str] | None,
    filt: str,
    suffix: str,
) -> bool:
    """Put *filt* at the end of the picture's filters, in place: after the
    ``-vf`` chain (before a VAAPI upload), on the mapped output of a
    ``-filter_complex`` graph (renamed with *suffix*), or as a new ``-vf``.
    False when the video comes straight from an input of a graph."""
    if graph is not None:
        mapped = next(
            (
                (i, cmd[i + 1])
                for i in range(len(cmd) - 1)
                if cmd[i] == "-map" and cmd[i + 1].startswith("[")
            ),
            None,
        )
        if mapped is None:
            return False
        i, label = mapped
        renamed = label[:-1] + suffix + "]"
        cmd[graph[0] + 1] = f"{graph[1]};{label}{filt}{renamed}"
        cmd[i + 1] = renamed
    elif chain is not None:
        vf = chain[1]
        for upload in ("format=nv12,hwupload", "format=p010,hwupload"):  # VAAPI uploads last
            if vf.endswith(upload):
                head = vf[: -len(upload)].rstrip(",")
                vf = f"{head},{filt},{upload}" if head else f"{filt},{upload}"
                break
        else:
            vf = f"{vf},{filt}" if vf else filt
        cmd[chain[0] + 1] = vf
    else:
        cmd[-1:-1] = ["-vf", filt]
    return True


def _to_sdr(
    cmd: list[str],
    pix: tuple[int, str] | None,
    chain: tuple[int, str] | None,
    graph: tuple[int, str] | None,
) -> list[str]:
    """Tone-map to SDR at the end of the picture's filters."""
    from core.filters import hdr_to_sdr_chain

    out_fmt = "yuv420p"
    if pix and pix[1] in ("yuv422p", "yuv444p"):
        out_fmt = pix[1]
    tone = hdr_to_sdr_chain(out_fmt=out_fmt)
    if not _add_video_filter(cmd, chain, graph, tone, "_sdr"):
        return cmd  # the video comes straight from an input: nothing to hang it on
    for flag in ("-color_primaries", "-color_trc", "-colorspace"):
        found = _value(cmd, flag)
        if found:
            del cmd[found[0] : found[0] + 2]
    cmd[-1:-1] = _SDR_TAGS
    return cmd
