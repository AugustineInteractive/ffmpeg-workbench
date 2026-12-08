"""Watch Folder on the Qt window: new files in a folder processed as they arrive."""

from __future__ import annotations

import shutil

import pytest

pytestmark = [pytest.mark.qt]


def _page(qt, watch, out):
    page = qt.open("watch_folder")
    if page.watching:
        page.stop()
    page.watcher.settle = 0.5
    assert page.chooser.choose("sharpen")
    page.watch_dir_var.set(str(watch))
    page.out_dir_var.set(str(out))
    return page


def test_the_page_shows_its_settings(qt):
    qt.open("watch_folder")
    texts = qt.texts("watch_folder")
    assert "Start watching" in texts and "What was done" in texts


def test_it_needs_its_folders(qt, tmp_path):
    page = _page(qt, tmp_path / "missing", tmp_path)
    assert not page.start()
    assert qt.messages("warning") and not page.watching


@pytest.mark.ffmpeg
def test_new_files_are_processed(qt, media, tmp_path):
    watch, out = tmp_path / "watch", tmp_path / "out"
    watch.mkdir()
    shutil.copyfile(media["h264"], watch / "old.mp4")  # there before: left alone
    page = _page(qt, watch, out)
    page.move_done_var.set(True)
    assert page.start(), qt.asked
    assert "only while the app is open" in page.status and page.active
    shutil.copyfile(media["h264"], watch / "new.mp4")
    qt.wait_for(lambda: (watch / "done" / "new.mp4").exists(), 300)
    qt.pump(2.0)  # a few more looks: nothing else is taken
    page.stop()
    page.move_done_var.set(False)
    qt.wait_idle()
    assert sorted(p.name for p in out.iterdir()) == ["new_sharpen.mp4"]
    assert (watch / "old.mp4").exists()
    assert any("new.mp4" in r and "new_sharpen.mp4" in r for r in page.rows)


@pytest.mark.ffmpeg
def test_results_saved_into_the_watched_folder_never_loop(qt, media, tmp_path):
    watch = tmp_path / "watch"
    watch.mkdir()
    page = _page(qt, watch, watch)
    page.watcher.settle = 0.3
    assert page.start()
    shutil.copyfile(media["h264"], watch / "a.mp4")
    qt.wait_for(lambda: (watch / "a_sharpen.mp4").exists(), 300)
    qt.pump(3.0)
    page.stop()
    qt.wait_idle()
    assert sorted(p.name for p in watch.iterdir()) == ["a.mp4", "a_sharpen.mp4"]
