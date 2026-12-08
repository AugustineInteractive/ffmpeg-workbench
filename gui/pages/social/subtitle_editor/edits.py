"""gui/pages/social/subtitle_editor/edits.py - the Subtitle Editor's edits as the
page asks for them: core/ops/subedit.py's, each with the rows to choose after it."""

from __future__ import annotations

from core.ops import subedit as se
from core.subdoc import SubDoc


def added(after: int | None, doc: SubDoc) -> tuple[SubDoc, list[int]]:
    new, row = se.add_after(doc, after)
    return new, [row]


def deleted(rows: list[int], doc: SubDoc) -> tuple[SubDoc, list[int]]:
    new = se.delete(doc, rows)
    return new, [min(rows[0], len(new.cues) - 1)] if new.cues else []


def split(row: int, at: int | None, doc: SubDoc) -> tuple[SubDoc, list[int]]:
    return se.split(doc, row, at), [row]


def joined(rows: list[int], doc: SubDoc) -> tuple[SubDoc, list[int]]:
    new, row = se.join(doc, rows)
    return new, [row]


def shifted(scope: str, rows: list[int], by: int, doc: SubDoc) -> tuple[SubDoc, list[int]]:
    moving = se.rows_to_shift(scope, rows, len(doc.cues))
    return se.shift(doc, moving, by), rows
