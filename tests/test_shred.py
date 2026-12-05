"""Secure delete (core/shred.py) and turning the log off (core/logs.py)."""

import logging
import os

from core import logs, shred


def test_files_are_written_over_then_deleted(tmp_path, monkeypatch):
    secret = tmp_path / "secret.txt"
    secret.write_bytes(b"my password is hunter2" * 1000)
    folder = tmp_path / "old logs"
    (folder / "deep").mkdir(parents=True)
    (folder / "a.log").write_text("one", encoding="utf-8")
    (folder / "deep" / "b.log").write_text("two", encoding="utf-8")
    keep = tmp_path / "keep.txt"
    keep.write_text("stays", encoding="utf-8")

    written: list[bytes] = []
    real_open = open

    def watching(path, mode="r", *a, **k):  # what each pass writes over the secret
        fh = real_open(path, mode, *a, **k)
        if "secret" in str(path) and "+" in mode:
            write = fh.write

            def spy(data):
                written.append(bytes(data[:8]))
                return write(data)

            fh.write = spy
        return fh

    monkeypatch.setattr("builtins.open", watching)
    seen: list[tuple[int, int]] = []
    done = shred.shred([str(secret), str(folder)], progress=lambda a, b: seen.append((a, b)))
    monkeypatch.setattr("builtins.open", real_open)

    assert done.files == 3 and not done.failed
    assert done.size == 22 * 1000 + 3 + 3
    assert not secret.exists() and not folder.exists() and keep.exists()
    assert seen[-1] == (3, 3)
    assert written and written[-1] == b"\0" * 8  # random first, zeros last
    assert any(chunk != b"\0" * 8 for chunk in written)
    assert sorted(os.listdir(tmp_path)) == ["keep.txt"]  # no renamed left-overs


def test_a_missing_file_is_reported_not_raised(tmp_path):
    done = shred.shred([str(tmp_path / "gone.txt")])
    assert done.files == 0 and not done.failed  # nothing there: nothing to do
    assert shred.files_in([str(tmp_path / "gone.txt")]) == []


def test_the_log_can_be_turned_off_and_on(tmp_path, monkeypatch):
    monkeypatch.setattr(logs, "log_file", lambda: str(tmp_path / "app.log"))
    root = logging.getLogger(logs.LOGGER_NAME)
    before = list(root.handlers)
    try:
        for h in [h for h in root.handlers if isinstance(h, logging.FileHandler)]:
            root.removeHandler(h)
        logs.set_keeping(True)
        logging.getLogger("crossfader.test").warning("kept")
        logs.set_keeping(False)
        logging.getLogger("crossfader.test").warning("not kept")
        text = (tmp_path / "app.log").read_text(encoding="utf-8")
        assert "kept" in text and "not kept" not in text
        assert not [h for h in root.handlers if isinstance(h, logging.FileHandler)]
    finally:
        logs.set_keeping(False)
        for h in before:
            if h not in root.handlers:
                root.addHandler(h)
