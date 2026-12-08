"""gui/pages/social/intro_maker/page.py - Intro / Outro Maker

Make a title card (bumper) and optionally put it before and/or after a video.

* Backgrounds: solid colour, real gradients (linear or radial), black, or any
  image / video (cover-fitted, looped).
* Title + subtitle in any bundled font with fade, slide, zoom or typewriter
  animation (rendered by libass - see core/ass.py), fade from/to black.
* Optional music, trimmed and faded to the card length; an optional logo.
* Attaching uses one normalising concat pass (core/concat.py): the card is
  made at the video's own size and frame rate, audio is kept on both parts.
"""

from __future__ import annotations

import contextlib
import os
import shutil
from typing import ClassVar

from PySide6.QtCore import Property, Slot

from core import encoders as enc
from core import ffmpeg as ff
from core import filekinds, ui
from core.i18n import Labels, t
from core.ops import intro_card as ic
from core.ops.shared import frame_rate
from core.paths import temp_dir, user_videos_dir
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.preview import Preview
from gui.kit.var import StringVar
from gui.pages.social.intro_maker.card import BACKGROUNDS, CardDesign

ATTACH = Labels(
    "intro_maker.attach",
    {
        "none": "Just make the card",
        "before": "Put it before the video (intro)",
        "after": "Put it after the video (outro)",
        "both": "Before and after",
    },
)

#: what the card preview "plays" (its frames are made in Python, not from a file)
_CARD = "intro-card"


class IntroMakerPage(Page):
    TOOL = ToolId.INTRO_OUTRO_MAKER
    accepted_kinds = ("video", "image", "audio")
    #: the names Builder recipes saved these settings under before they moved into the card
    RECIPE_KEYS: ClassVar[dict[str, str]] = {
        "card.anim_var": "anim_var",
        "card.bg_var": "bg_var",
        "card.dur_var": "dur_var",
        "card.fade_var": "fade_var",
        "card.font_var": "font_var",
        "card.fps_var": "fps_var",
        "card.grad_var": "grad_var",
        "card.pos_var": "pos_var",
        "card.res_var": "res_var",
        "card.size_var": "size_var",
        "card.sub_var": "sub_var",
        "card.title_var": "title_var",
        "card.bg_row.var": "bg_row.var",
        "card.music_row.var": "music_row.var",
    }

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._preview_job: str | None = None
        self._work: str | None = None
        self._shots = 0
        self._frame_args: tuple[ic.CardLook, int, int, str, float, str] | None = None
        self.card = CardDesign(self._schedule)
        self.preview = Preview(384, 216)
        self.preview.make_frame = self._card_png
        self.attach_var = StringVar(ATTACH["none"])
        self.main_row = FileBox()
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9", "prores"))
        self.out_row = SaveBox(suggest=self._suggest)
        self.main_action = self._render
        self._schedule()

    def _g_attach(self) -> list[str]:
        return list(ATTACH.values())

    attachChoices = Property("QVariantList", _g_attach, constant=True)  # type: ignore[assignment]

    @Slot()
    def surprise(self) -> None:
        """🎲 Surprise me: a random look for the card."""
        self.card.surprise()

    def attach_key(self) -> str:
        return ATTACH.code_of(self.attach_var.get(), "none")

    def load_file(self, path: str) -> bool:
        """A dropped file: a video becomes the main video (as an intro, unless
        attaching was already chosen), a picture the background, audio the music."""
        kind = filekinds.kind_of(path)
        if kind == "video":
            self.main_row.set(path)
            if self.attach_key() == "none":
                self.attach_var.set(ATTACH["before"])
        elif kind == "image":
            self.card.bg_var.set(BACKGROUNDS["file"])
            self.card.bg_row.set(path)
        elif kind == "audio":
            self.card.music_row.set(path)
        else:
            return False
        self._schedule()
        return True

    def _suggest(self) -> str:
        main = self.main_row.path
        if main and self.attach_key() != "none":
            return self.suggest_output(
                main, "with_intro" if self.attach_key() != "after" else "with_outro"
            )
        return os.path.join(user_videos_dir(), "title_card.mp4")

    # ── preview ──────────────────────────────────────────────────────────────
    def _schedule(self) -> None:
        if self._preview_job is not None:
            ui.after_cancel(self._preview_job)
        self._preview_job = self.after(400, self._show_card)

    def _show_card(self) -> None:
        """The card's picture a little way in, made from the settings now."""
        self._preview_job = None
        try:
            dur = self.card.length()
        except ValueError:
            return
        w, h = self.card.size()
        if self._work is None:
            self._work = temp_dir("intro_preview_")
        self._shots += 1
        path = self.card.script(w, h, dur).write(os.path.join(self._work, f"card{self._shots}.ass"))
        old = os.path.join(self._work, f"card{self._shots - 3}.ass")
        with contextlib.suppress(OSError):
            os.remove(old)
        fps = str(int(self.card.fps_var.get() or 30))
        self._frame_args = (self.card.look(w, h), w, h, fps, dur, path)
        self.preview.load(_CARD, dur, min(dur * 0.6, 2.5))

    def _card_png(self, _path: str, at: float, w: int, h: int) -> bytes | None:
        """The preview's frame (on a worker): FFmpeg draws the card."""
        args = self._frame_args
        if args is None:
            return None
        cmd = ic.preview_cmd(*args, at, (w, h))
        r = ff.capture(cmd, timeout=60, text=False)
        return r.stdout if r.returncode == 0 and r.stdout.startswith(b"\x89PNG") else None

    # ── render ───────────────────────────────────────────────────────────────
    def _inputs(self, main: str) -> list[str]:
        """The files the result is made from (never written over)."""
        card = self.card
        files = (main, card.bg_row.path, card.music_row.path, card.logo_row.path)
        return [p for p in files if p]

    def _pictures_ok(self) -> bool:
        """The background file (when chosen) and the logo can be read; if not, said."""
        bg = self.card.bg_row.path
        if self.card.bg_kind() == "file" and (
            common.check_source(self, bg, need_video=True, what="Background") is None
        ):
            return False
        logo = self.card.logo_row.path
        return not logo or common.check_source(self, logo, need_video=True, what="Logo") is not None

    def _checked(self) -> tuple[float, ff.MediaInfo | None] | None:
        """The card's length and the main video (when attaching); None, said why,
        when something can't be used."""
        try:
            dur = self.card.length()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return None
        main_info = None
        if self.attach_key() != "none":
            main_info = common.check_source(self, self.main_row.path, what="Main video")
            if main_info is None:
                return None
        if not self._pictures_ok():
            return None
        return dur, main_info

    def _render(self) -> None:
        checked = self._checked()
        if checked is None:
            return
        dur, main_info = checked
        mode, main = self.attach_key(), self.main_row.path
        out = self.confirm_output(self.out_row.path or self._suggest(), self._inputs(main))
        if not out:
            return
        self.out_row.set(out)
        container = common.container_of(out)
        if main_info is not None:
            w, h = common.even_size(main_info)
            fps = frame_rate(main_info)
        else:
            w, h = self.card.size()
            fps = self.card.fps_var.get() or "30"
        total = dur * (2 if mode == "both" else 1) + (main_info.duration if main_info else 0)
        job = ic.IntroJob(
            look=self.card.look(w, h),
            script=self.card.script(w, h, dur),
            attach=mode,
            main=main,
            size=(w, h),
            fps=str(fps),
            duration=dur,
            venc=self.encoder.video_encode(container),
            audio_codec=enc.default_audio_for(container),
        )
        self.log_line(
            f"Card {w}×{h} @ {fps} fps, {dur:g}s"
            + (f" → {ATTACH[mode].lower()}" if mode != "none" else "")
        )
        common.queue_job(
            self,
            common.Job(
                name="Intro/Outro", out=out, work=job.run, duration=total, inputs=self._inputs(main)
            ),
        )

    def on_app_closing(self) -> None:
        if self._work:
            shutil.rmtree(self._work, ignore_errors=True)
            self._work = None
