"""Special Effects Studio.

Six sub-tabs covering the most popular video effects used on YouTube,
TikTok, Instagram Reels, and short-form content platforms.

Sub-tabs
────────
  1. Intros        - Fade-in, Zoom Burst, Slide In, Spin In, Split Open
  2. Outros        - Fade Out, Freeze & Zoom Out, Blur Dissolve, Iris Close
  3. Overlays      - Emoji Burst, Lower Third, Subscribe Bump, Countdown, Progress Bar
  4. Glitch & Vibe - RGB Chromatic Split, VHS Retro, Film Grain, Vignette, Light Leak
  5. Motion        - Camera Shake, Zoom Punch, Ken Burns, Whip Pan Blur, Heartbeat Pulse
  6. Branding      - Meme Caption, Cinematic Bars, Corner Logo Burn, Social Watermark

All effects use FFmpeg filter chains. The video is never cropped or
shortened unless the user explicitly chooses to trim - intro and outro
effects overlay onto the existing video so no content is lost.

The page is built from parts, one file each, each class adding to the one
before it: state (what the parts share) -> engine -> intros -> outros ->
overlays -> glitch -> motion -> branding -> tab (the page itself).
"""

from tabs.visuals.effects.tab import SpecialEffectsTab

__all__ = ["SpecialEffectsTab"]
