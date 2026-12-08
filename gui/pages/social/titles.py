"""gui/pages/social/titles.py - Animated Titles

Burn animated title cards onto footage: lower thirds, chapter titles, name
tags, kinetic pop-ups and subtitle strips.  Any number of cards, each with
its own timing and accent colour, with a live preview.

Titles are rendered by libass from a generated ASS script (see core/ass.py):
real bold fonts from the bundled set, vector bars, smooth slides / fades /
pops, and any characters in the text.  Layout scales with the video size,
so 720p, 4K and vertical videos all look right.
"""

from __future__ import annotations

import contextlib
import os
import shutil
from collections.abc import Callable

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import ass, ui
from core import ffmpeg as ff
from core.i18n import Choices, Labels, t
from core.ops.shared import RenderJob
from core.ops.titles import Card, build_script, chapter_cards
from core.paths import temp_dir
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.preview import Preview
from gui.kit.time_fields import Moment
from gui.kit.var import DoubleVar, StringVar
from gui.kit.widgets import ColourBox, pick_other

STYLES = Labels(
    "titles.styles",
    {
        "lower_third": "Lower third (sliding bar)",
        "chapter": "Chapter title (dimmed frame)",
        "name_tag": "Name tag (corner box)",
        "kinetic": "Kinetic pop (word by word)",
        "strip": "Subtitle strip (bottom banner)",
    },
)
SIZES = Choices("titles.sizes", {"Small": 0.8, "Medium": 1.0, "Large": 1.25})


class CardRow(QObject):
    """One title card on the page: its settings (by 1.4's names) and its colour."""

    titleChanged = Signal()

    def __init__(
        self,
        card: Card,
        *,
        here: Callable[[], float],
        on_use: Callable[[CardRow], object],
        on_change: Callable[[], object],
    ) -> None:
        super().__init__()
        self.style = StringVar(STYLES.get(card.style, STYLES["lower_third"]))
        self.line1 = StringVar(card.line1)
        self.line2 = StringVar(card.line2)
        self.start_at = Moment(
            f"{card.start:g}",
            here=here,
            on_change=lambda: on_use(self),
            tip=t("time_fields.from_the_frame_shown"),
        )
        self.start = self.start_at.var
        self.duration = StringVar(f"{card.duration:g}")
        self.swatch = ColourBox(card.accent, on_change=lambda _c: on_change())
        self._title = ""
        for var in (self.style, self.line1, self.line2, self.start, self.duration):
            var.trace_add("write", lambda *_: on_change())

    def number(self, n: int) -> None:
        self._title = t("titles.card_i", i=n).strip()
        self.titleChanged.emit()

    def _g_style(self) -> QObject:
        return self.style

    def _g_line1(self) -> QObject:
        return self.line1

    def _g_line2(self) -> QObject:
        return self.line2

    def _g_start(self) -> QObject:
        return self.start_at

    def _g_duration(self) -> QObject:
        return self.duration

    def _g_swatch(self) -> QObject:
        return self.swatch

    def _g_title(self) -> str:
        return self._title

    styleVar = Property(QObject, _g_style, constant=True)  # type: ignore[assignment]
    line1Var = Property(QObject, _g_line1, constant=True)  # type: ignore[assignment]
    line2Var = Property(QObject, _g_line2, constant=True)  # type: ignore[assignment]
    startMoment = Property(QObject, _g_start, constant=True)  # type: ignore[assignment]
    durationVar = Property(QObject, _g_duration, constant=True)  # type: ignore[assignment]
    swatchBox = Property(QObject, _g_swatch, constant=True)  # type: ignore[assignment]
    title = Property(str, _g_title, notify=titleChanged)  # type: ignore[assignment]


class TitlesPage(Page):
    TOOL = ToolId.ANIMATED_TITLES
    cardsChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self.rows: list[CardRow] = []
        self._active: CardRow | None = None
        self._info: ff.MediaInfo | None = None
        self._job: str | None = None
        self._preview_dir: str | None = None
        self._preview_n = 0
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self.preview = Preview(480, 270)
        self.pos_var = DoubleVar(0.0)
        self.font_var = StringVar("Montserrat")
        self.size_var = StringVar(SIZES.label("Medium"))
        self.anim_var = StringVar("0.35")
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9", "prores"))
        self.out_row = SaveBox(suggest=lambda: self.suggest_output(self.src_row.path, "titled"))
        for var in (self.font_var, self.size_var, self.anim_var):
            var.trace_add("write", lambda *_: self._schedule())
        self.pos_var.trace_add("write", lambda *_: self.preview.show(float(self.pos_var.get())))
        self.add_card(Card("lower_third", "Jane Smith", "Director of Photography", 1.0, 4.0))
        self.add_card(Card("chapter", "Chapter One", "The beginning", 6.0, 4.0, "#FFB300"))
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_cards(self) -> list[QObject]:
        return list(self.rows)

    def _g_styles(self) -> list[str]:
        return list(STYLES.values())

    def _g_fonts(self) -> list[str]:
        return ass.families()

    def _g_sizes(self) -> list[str]:
        return list(SIZES)

    cardRows = Property("QVariantList", _g_cards, notify=cardsChanged)  # type: ignore[assignment]
    styleChoices = Property("QVariantList", _g_styles, constant=True)  # type: ignore[assignment]
    fontChoices = Property("QVariantList", _g_fonts, constant=True)  # type: ignore[assignment]
    sizeChoices = Property("QVariantList", _g_sizes, constant=True)  # type: ignore[assignment]

    # ── cards ───────────────────────────────────────────────────────────────
    @Slot()
    def addCard(self) -> None:
        self.add_card()

    def add_card(self, card: Card | None = None) -> CardRow:
        card = card or Card(start=self._next_start())
        row = CardRow(
            card,
            here=lambda: float(self.pos_var.get()),
            on_use=self._use,
            on_change=self._schedule,
        )
        self.rows.append(row)
        row.number(len(self.rows))
        self._active = row
        self.cardsChanged.emit()
        self._schedule()
        return row

    @Slot()
    def from_chapters(self) -> None:
        """A chapter title card at each of the video's chapters."""
        made = chapter_cards(self._info.chapters if self._info else (), untitled=t("titles.ch_n"))
        if not made:
            dialogs.showinfo(t("tab.animated_titles"), t("titles.no_chapters"))
        for card in made:
            self.add_card(card)

    def _next_start(self) -> float:
        """A new card's start: five seconds after the last card's, else 1 s."""
        if not self.rows:
            return 1.0
        try:
            return ff.parse_time(self.rows[-1].start.get()) + 5
        except ValueError:
            return 1.0

    # ── i / o and the ◉ buttons: a card starts / ends at the frame shown ──
    @Slot(QObject)
    def useCard(self, row: QObject) -> None:
        if isinstance(row, CardRow):
            self._use(row)

    def _use(self, row: CardRow) -> None:
        self._active = row

    def _card(self) -> CardRow | None:
        row = self._active
        return row if row in self.rows else (self.rows[-1] if self.rows else None)

    @Slot(QObject)
    def endHere(self, row: QObject) -> None:
        if not isinstance(row, CardRow):
            return
        self._use(row)
        try:
            start = ff.parse_time(row.start.get())
        except ValueError:
            return
        length = float(self.pos_var.get()) - start
        if length > 0:
            row.duration.set(f"{length:.3f}".rstrip("0").rstrip("."))

    def mark_in(self) -> None:
        row = self._card()
        if row is not None:
            row.start.set(ff.format_time(float(self.pos_var.get())))

    def mark_out(self) -> None:
        row = self._card()
        if row is not None:
            self.endHere(row)

    @Slot(QObject)
    def removeCard(self, row: QObject) -> None:
        self._remove(row)

    def _remove(self, row: QObject) -> None:
        if isinstance(row, CardRow) and row in self.rows:
            self.rows.remove(row)
            for i, r in enumerate(self.rows, 1):
                r.number(i)
            self.cardsChanged.emit()
            self._schedule()

    @Slot(QObject)
    def showCard(self, row: QObject) -> None:
        if not isinstance(row, CardRow):
            return
        try:
            start = ff.parse_time(row.start.get())
            dur = float(row.duration.get())
        except ValueError:
            return
        self.pos_var.set(start + min(1.0, dur / 2))

    # ── Model ────────────────────────────────────────────────────────────────
    def cards(self) -> list[Card]:
        """Cards from the page; raises ValueError naming the bad field."""
        out: list[Card] = []
        for i, v in enumerate(self.rows, 1):
            try:
                start = ff.parse_time(v.start.get())
            except ValueError:
                raise ValueError(f"Card {i}: start time '{v.start.get()}' is not a time.") from None
            dur = common.number(v.duration.get(), t("titles.card_i_duration", i=i), 0.2, 3600)
            style = STYLES.code_of(v.style.get(), "lower_third")
            out.append(Card(style, v.line1.get(), v.line2.get(), start, dur, v.swatch.colour))
        return out

    def script(self, width: int, height: int) -> ass.Script:
        try:
            anim = common.number(self.anim_var.get() or "0.35", t("titles.animation"), 0.05, 3)
        except ValueError:
            anim = 0.35
        return build_script(
            self.cards(),
            width,
            height,
            font=self.font_var.get(),
            scale=SIZES.get(self.size_var.get(), 1.0),
            anim=anim,
        )

    # ── Preview ──────────────────────────────────────────────────────────────
    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        dur = self._info.duration if self._info else 0.0
        self.preview.load(path, dur, 0.0)
        if self.rows:
            self.showCard(self.rows[0])
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "titled"))
        self._schedule()

    @Slot()
    def surprise(self) -> None:
        """🎲 Surprise me: every card a random style, and a random font."""
        for row in self.rows:
            row.style.set(pick_other(list(STYLES.values()), row.style.get()))
        self.font_var.set(pick_other(ass.families(), self.font_var.get()))
        self._schedule()

    def _schedule(self) -> None:
        if self._job is not None:
            ui.after_cancel(self._job)
        self._job = self.after(250, self._refresh)

    def _refresh(self) -> None:
        self._job = None
        info = self._info
        if info is None or not info.has_video:
            return
        try:
            w, h = common.even_size(info)
            sc = self.script(w, h)
        except ValueError:
            return
        if self._preview_dir is None:
            self._preview_dir = temp_dir("titles_preview_")
        self._preview_n += 1
        path = os.path.join(self._preview_dir, f"p{self._preview_n}.ass")
        sc.write(path)
        old = os.path.join(self._preview_dir, f"p{self._preview_n - 3}.ass")
        if os.path.exists(old):
            with contextlib.suppress(OSError):
                os.remove(old)
        self.preview.set_filter(ass.subtitles_filter(path), keep_time=True)

    # ── Render ───────────────────────────────────────────────────────────────
    def _checked_cards(self, info: ff.MediaInfo) -> list[Card] | None:
        """The cards, or None after saying what's wrong with them."""
        try:
            cards = self.cards()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return None
        if not cards:
            dialogs.showwarning(t("common.warning"), t("titles.add_at_least_one_title_card"))
            return None
        late = [i for i, c in enumerate(cards, 1) if c.start >= info.duration > 0]
        if late:
            dialogs.showwarning(
                t("common.warning"),
                t(
                    "titles.card_late_starts_after_the_video_ends",
                    late=late[0],
                    duration=ff.format_time(info.duration),
                ),
            )
            return None
        return cards

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None or self._checked_cards(info) is None:
            return
        out = common.output_for(self, self.out_row, src, "titled")
        if not out:
            return
        work = temp_dir("titles_")
        w, h = common.even_size(info)
        path = self.script(w, h).write(os.path.join(work, "titles.ass"))
        chain = ass.subtitles_filter(path)

        def done(rc: int) -> None:
            shutil.rmtree(work, ignore_errors=True)
            self.show_result(rc, out)

        common.render(
            self,
            RenderJob(src=src, info=info, out=out, chain=chain, name="Animated Titles"),
            encoder=self.encoder,
            on_done=done,
        )

    def on_app_closing(self) -> None:
        if self._preview_dir:
            shutil.rmtree(self._preview_dir, ignore_errors=True)
            self._preview_dir = None  # a new one is made if the page is used again
