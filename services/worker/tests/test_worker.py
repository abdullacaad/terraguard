import threading
from urllib.request import urlopen

from worker.main import (
    PROCESSED,
    InMemoryQueue,
    metrics_server,
    poll_forever,
)


def test_in_memory_queue_receives_messages_in_order():
    queue = InMemoryQueue(["a", "b"])
    assert queue.receive(1) == ["a"]
    assert queue.receive(5) == ["b"]
    assert queue.receive(1) == []


def test_in_memory_queue_depth_decreases():
    queue = InMemoryQueue(["a", "b", "c"])
    assert queue.depth() == 3
    queue.receive(2)
    assert queue.depth() == 1


def test_in_memory_acknowledge_is_safe_noop():
    queue = InMemoryQueue(["event"])
    message = queue.receive()[0]
    assert queue.acknowledge(message) is None


def test_poll_loop_processes_and_acknowledges_messages(monkeypatch):
    class OneShotQueue:
        def __init__(self):
            self.acked = []
            self.done = False

        def receive(self, max_messages=1):
            if self.done:
                stop.set()
                return []
            self.done = True
            return ["event-1"]

        def acknowledge(self, message):
            self.acked.append(message)

    queue = OneShotQueue()
    stop = threading.Event()
    before = PROCESSED._value.get()
    poll_forever(queue, stop_event=stop, idle_seconds=0.001)
    assert queue.acked == ["event-1"]
    assert PROCESSED._value.get() == before + 1


def test_poll_loop_stops_without_aws():
    queue = InMemoryQueue([])
    stop = threading.Event()
    stop.set()
    poll_forever(queue, stop_event=stop, idle_seconds=0.001)


def test_metrics_server_exposes_prometheus_metrics():
    server = metrics_server(0)
    try:
        port = server.server_address[1]
        with urlopen(f"http://127.0.0.1:{port}/metrics", timeout=2) as response:
            body = response.read().decode()
        assert response.status == 200
        assert "terraguard_worker_messages_processed_total" in body
    finally:
        server.shutdown()
        server.server_close()
