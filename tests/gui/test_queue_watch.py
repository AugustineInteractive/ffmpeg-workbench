"""When the queue finishes on the Qt window: a countdown to what was chosen, used once."""

from __future__ import annotations

import threading

import pytest

from core.power import WhenDone

pytestmark = [pytest.mark.qt]


@pytest.fixture
def acted(monkeypatch):
    from core import power

    done: list[WhenDone] = []
    monkeypatch.setattr(power, "act", done.append)
    return done


def _job(ok: bool = True):
    from core.queue_manager import RenderQueueManager

    RenderQueueManager.get_instance().enqueue(
        "job", work=lambda progress_cb, cancel_fn: 0 if ok else 1
    )


def test_sleep_counts_down_then_acts(qt, acted):
    from core.queue_manager import RenderQueueManager

    q = RenderQueueManager.get_instance()
    watch = qt.shell.queue_watch
    q.set_when_done(WhenDone.SLEEP)
    _job()
    qt.wait_idle(30)
    qt.wait_for(lambda: watch.countdown is not None, 10)
    watch.countdown.finish()
    qt.wait_for(lambda: acted == [WhenDone.SLEEP], 10)
    assert q.run.when_done is WhenDone.NOTHING  # used once


def test_a_failed_job_holds_it_back(qt, acted):
    from core.queue_manager import RenderQueueManager

    q = RenderQueueManager.get_instance()
    q.set_when_done(WhenDone.SHUTDOWN)
    both = threading.Event()

    def first(progress_cb, cancel_fn) -> int:
        both.wait(10)
        return 0

    q.enqueue("job", work=first)
    _job(ok=False)
    both.set()
    qt.wait_idle(30)
    qt.pump(0.3)
    assert qt.shell.queue_watch.countdown is None and acted == []
    assert any("not shut down" in m for m in qt.messages("warning"))
