"""gui/icons.py - the icon each tool and sidebar section shows (Lucide names,
gui/qml/icons/<name>.svg).  A tool missing here shows its section's icon."""

from __future__ import annotations

from core.tools import Category, ToolId

TOOLS: dict[str, str] = {
    "timeline": "clapperboard",
    "all_in_one": "zap",
    "crossfader": "shuffle",
    "trimmer": "scissors",
    "splitter": "split",
    "splicer": "combine",
    "batch_joiner": "link",
    "rotate_flip": "rotate-cw",
    "side_by_side": "columns-2",
    "beat_sync": "drum",
    "smart_reframe": "scan-face",
    "crop": "crop",
    "reverser": "rewind",
    "freeze_frame": "snowflake",
    "clip_looper": "repeat",
    "sequencer": "list-video",
    "scene_detect": "scan-search",
    "shortifier": "smartphone",
    "auto_cropper": "scan",
    "gif_maker": "image-play",
    "webm_maker": "globe",
    "watermark": "droplet",
    "image_watermark": "stamp",
    "hard_subber": "captions",
    "auto_subs": "message-square-text",
    "subtitle_converter": "file-text",
    "subtitle_editor": "file-pen-line",
    "titles": "type",
    "frame_extractor": "images",
    "contact_sheet": "layout-grid",
    "snapshot": "camera",
    "intro_maker": "film",
    "slideshow": "gallery-horizontal",
    "chapter_markers": "bookmark",
    "thumbnail": "image",
    "collage": "layout-dashboard",
    "youtube": "download",
    "webcam": "webcam",
    "highlights": "sparkles",
    "screen_recorder": "monitor-dot",
    "silence": "volume-off",
    "extractor": "music",
    "replacer": "replace",
    "loudness": "gauge",
    "sync": "timer",
    "muter": "volume-x",
    "dynamics": "sliders-horizontal",
    "mixer": "sliders-vertical",
    "voice_isolation": "mic",
    "voice_changer": "audio-lines",
    "tts": "speech",
    "waveform": "audio-waveform",
    "laugh_track": "laugh",
    "ducker": "arrow-down-wide-narrow",
    "karaoke": "mic-vocal",
    "exporter": "file-audio",
    "midifier": "piano",
    "downsizer": "minimize-2",
    "proxy": "feather",
    "codec": "cpu",
    "hdr": "sun-moon",
    "tracks": "layers",
    "compare": "chart-column",
    "converter": "refresh-cw",
    "scaler": "ruler",
    "fps_interpolator": "gauge-circle",
    "encode_queue": "list-ordered",
    "presets": "save",
    "media_inspector": "info",
    "metadata_cleaner": "eraser",
    "batch": "package",
    "watch_folder": "folder-search",
    "media_gen": "flask-conical",
    "effects": "wand-sparkles",
    "lut": "palette",
    "color_correct": "sun",
    "color_match": "pipette",
    "scopes": "activity",
    "speed_ramp": "fast-forward",
    "deshaker": "vibrate",
    "bg_remove": "wand",
    "beauty": "sparkle",
    "green_key": "square-dashed",
    "denoise": "cloud-fog",
    "deinterlace": "tv",
    "sharpen": "focus",
    "pip": "picture-in-picture-2",
    "region_blur": "eye-off",
    "text_blur": "text-cursor-input",
    "zoom": "zoom-in",
    "transitions": "blend",
    "settings": "settings",
    "home": "house",
    "start": "rocket",
}

SECTIONS: dict[str, str] = {
    Category.PINNED.name: "pin",
    Category.CUTTING.name: "scissors",
    Category.SOCIAL.name: "share-2",
    Category.AUDIO.name: "volume-2",
    Category.TRANSCODER.name: "cog",
    Category.VISUALS.name: "palette",
    Category.CUSTOM.name: "puzzle",
    Category.SETTINGS.name: "settings",
    "FAVOURITES": "star",
}


def tool(key: str) -> str:
    """The icon for a tool (or a custom tab: a puzzle piece)."""
    if key in TOOLS:
        return TOOLS[key]
    try:
        from core.tools import spec

        return SECTIONS.get(spec(ToolId(key)).category.name, "box")
    except ValueError:
        return "puzzle"


def section(section_id: str) -> str:
    return SECTIONS.get(section_id, "folder")
