"""★ My presets on the Qt pages: saved, used, managed; job files written and opened."""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.qt]


@pytest.fixture
def page(qt):
    from core import user_presets as up

    p = qt.open("sharpen")
    yield p
    for name in up.names("sharpen"):
        up.delete("sharpen", name)


def test_a_preset_keeps_the_settings_and_puts_them_back(qt, page):
    from core import user_presets as up

    menu = page.my_presets
    page.amount_var.set(0.85)
    page.edges_var.set(True)
    qt.type_answer("Crisp")
    menu.save()
    assert up.names("sharpen") == ["Crisp"]
    page.amount_var.set(0.25)
    page.edges_var.set(False)
    menu.use("Crisp")
    assert page.amount_var.get() == pytest.approx(0.85) and page.edges_var.get() is True


def test_presets_are_renamed_ordered_and_deleted(qt, page):
    from core import user_presets as up

    menu = page.my_presets
    for name in ("A", "B"):
        qt.type_answer(name)
        menu.save()
    menu.move(0, 1)
    assert up.names("sharpen") == ["B", "A"]
    qt.type_answer("Bee")
    menu.rename("B")
    qt.answer(0)  # yes, delete it
    menu.delete("A")
    assert up.names("sharpen") == ["Bee"]


def test_a_cancelled_name_saves_nothing(qt, page):
    from core import user_presets as up

    qt.type_answer(None)
    page.my_presets.save()
    assert up.names("sharpen") == []


def test_a_job_file_reopens_the_tool_with_its_settings_and_file(qt, page, media, tmp_path):
    job = tmp_path / "sharp.ffwjob"
    page.src_row.set(media["h264"])
    page.amount_var.set(0.65)
    qt.choose_file(str(job))
    assert page.my_presets.saveJob() == str(job)
    page.amount_var.set(0.25)
    page.src_row.set("")
    qt.choose_file(str(job))
    assert page.my_presets.openJob()
    assert page.amount_var.get() == pytest.approx(0.65)
    assert page.src_row.path == media["h264"]
