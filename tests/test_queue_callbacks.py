"""A closed page stops hearing from the queue (core/queue_manager)."""

from core.queue_manager import RenderQueueManager


def test_a_callback_can_be_removed():
    q = RenderQueueManager.__new__(RenderQueueManager)
    q._update_callbacks = []

    def cb() -> None:
        pass

    q.register_update_callback(cb)
    q.unregister_update_callback(cb)
    q.unregister_update_callback(cb)  # twice: no harm
    assert q._update_callbacks == []
