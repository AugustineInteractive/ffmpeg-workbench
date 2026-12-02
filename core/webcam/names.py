"""
core/webcam/names.py - what Webcam Studio's choices are called (English; the
page translates them).  Kept apart from the modules that do the work, which
need the Vision pack, so the page can be built before the pack is ready.
"""

from __future__ import annotations

from typing import Final

#: live effects
EFFECTS: Final = {
    "none": "None",
    "mono": "Black & white",
    "sepia": "Sepia",
    "vintage": "Vintage film",
    "cool": "Cool blue",
    "warm": "Golden hour",
    "noir": "Film noir",
    "cartoon": "Cartoon",
    "sketch": "Pencil sketch",
    "comic": "Comic book",
    "neon": "Neon edges",
    "pixel": "Pixel art",
    "posterize": "Pop poster",
    "thermal": "Thermal camera",
    "night": "Night vision",
    "vhs": "VHS tape",
    "glitch": "Glitch",
    "mirror": "Mirror world",
    "kaleido": "Kaleidoscope",
    "trails": "Ghost trails",
    "timewarp": "Time warp scan",
    "invert": "Negative",
    "emboss": "Emboss",
    "blur": "Dreamy blur",
}

#: face stickers
STICKERS: Final = {
    "sunglasses": "Sunglasses",
    "nerd": "Big round glasses",
    "monocle": "Monocle",
    "eyepatch": "Pirate eye patch",
    "hero_mask": "Hero mask",
    "party_hat": "Party hat",
    "crown": "Crown",
    "top_hat": "Top hat",
    "cowboy": "Cowboy hat",
    "halo": "Halo",
    "devil": "Devil horns",
    "cat": "Cat ears & whiskers",
    "bunny": "Bunny ears",
    "bear": "Bear ears & nose",
    "flowers": "Flower crown",
    "moustache": "Moustache",
    "clown": "Clown nose",
    "blush": "Rosy cheeks",
    "beard": "Big beard",
    "bowtie": "Bow tie",
    "googly": "Googly eyes",
    "heart_eyes": "Heart eyes",
    "star_eyes": "Star eyes",
    "censor": "Censor bar",
}

#: reactive effects
REACTIONS: Final = {
    "rainbow": "Mouth open: rainbow",
    "fire": "Mouth open: fire breath",
    "bubbles": "Mouth open: bubbles",
    "hearts": "Eyes closed: floating hearts",
    "sleepy": "Eyes closed: Zzz",
    "sparkle": "Smile wide: sparkles",
}

#: where a person's own sticker sits
ANCHOR_NAMES: Final = {
    "top": "Top of the head",
    "forehead": "Forehead",
    "eyes": "Eyes",
    "nose": "Nose",
    "mouth": "Mouth",
    "chin": "Chin",
    "neck": "Neck",
}
#: where the two layers go in each layout (core/webcam/compose.py)
#: id -> [(x, y, width, height, fill) for the bottom layer, the top layer]
LAYOUTS: Final = {
    "full": ((0.5, 0.5, 1.0, 1.0, True), (0.5, 0.5, 1.0, 1.0, True)),
    "corner": ((0.5, 0.5, 1.0, 1.0, True), (0.82, 0.78, 0.32, 0.32, False)),
    "corner_left": ((0.5, 0.5, 1.0, 1.0, True), (0.18, 0.78, 0.32, 0.32, False)),
    "side": ((0.25, 0.5, 0.5, 1.0, True), (0.75, 0.5, 0.5, 1.0, True)),
    "stack": ((0.5, 0.25, 1.0, 0.5, True), (0.5, 0.75, 1.0, 0.5, True)),
}
#: layouts of the two layers
LAYOUT_NAMES: Final = {
    "full": "One over the other, both full size",
    "corner": "Second in the bottom-right corner",
    "corner_left": "Second in the bottom-left corner",
    "side": "Side by side",
    "stack": "One above the other",
}
#: what is taken out of a layer's background
CUTOUT_NAMES: Final = {
    "none": "Nothing - keep the whole picture",
    "people": "The background, by AI (no green screen needed)",
    "green": "A green (or any colour) screen",
}
#: how a layer moves about the picture
MOTION_NAMES: Final = {
    "still": "Stays where it is",
    "bounce": "Bounces around (like the old screensaver)",
    "drift": "Drifts slowly about",
    "orbit": "Circles the middle",
    "bob": "Bobs up and down",
}
BEHIND_NAMES: Final = {
    "scene": "Show the layer underneath",
    "blur": "Its own background, blurred",
}

#: one layer's settings as the page keeps them (plain values; core/webcam/
#: compose.py layer_from() makes the real thing once the Vision pack is ready)
LAYER_DEFAULTS: Final[dict[str, object]] = {
    "visible": True,
    "mirror": False,
    "flip": False,
    "rotate": 0,
    "zoom": 1.0,
    "pan_x": 0.0,
    "pan_y": 0.0,
    "follow_face": False,
    "brightness": 0.0,
    "contrast": 0.0,
    "saturation": 0.0,
    "warmth": 0.0,
    "tint": 0.0,
    "exposure": 0.0,
    "sharpness": 0.0,
    "low_light": False,
    "effect": "none",
    "stickers": (),
    "reactions": (),
    "custom": (),  # ((path, anchor, size), ...)
    "beauty": False,
    "smooth": 0.45,
    "tone": 0.3,
    "eyes": 0.25,
    "teeth": 0.25,
    "glow": 0.0,
    "cutout": "none",
    "key_colour": "#00B140",
    "key_range": 0.35,
    "behind": "scene",
    "match_scene": 0.0,
    "replace_face": False,
    "face_target": (0.5, 0.4),
    "x": 0.5,
    "y": 0.5,
    "size": 1.0,
    "height": 0.0,
    "fill": True,
    "opacity": 1.0,
    "motion": "still",
    "motion_speed": 1.0,
    "bounce_tint": False,
}
