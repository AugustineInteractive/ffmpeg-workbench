"""Animated Titles, Intro/Outro Maker, Frame Extractor, Hard-Subber and
Slideshow Maker: pure helpers plus real renders through the GUI."""

from core import ass

NASTY_TEXT = "Don't stop: 50% off, {now} [ok]; \\o/ \\N é"


def test_ass_escape_keeps_text_literal():
    esc = ass.escape(NASTY_TEXT)
    assert "\\{now\\}" in esc and "{" not in esc.replace("\\{", "")
    assert "\\" + ass.ZWSP + "N" in esc  # a literal backslash-N, not a line break
    assert ass.escape("a\nb") == "a\\Nb"
    assert ass.colour("#112233", 0.0) == "&H00332211"
    assert ass.ts(3725.456) == "1:02:05.46"
