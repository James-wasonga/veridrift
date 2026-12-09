"""In-process durable worker: polls persisted runs, bounded concurrency, stale-job recovery on start."""
from __future__ import annotations

import logging
import threading

from app.config import get_settings
from services.runs import claim_next_run, execute_run, recover_stale_runs

log = logging.getLogger("veridrift.worker")
_stop = threading.Event()
_threads: list[threading.Thread] = []


def _loop() -> None:
    idle = 0
    while not _stop.is_set():
        idle += 1
        if idle % 60 == 0:
            try:
                recover_stale_runs()
            except Exception:  # pragma: no cover
                log.exception("stale recovery failed")
        try:
            rid = claim_next_run()
        except Exception:  # pragma: no cover - db hiccup
            log.exception("claim failed")
            rid = None
        if rid:
            execute_run(rid)
        else:
            _stop.wait(1.0)


def start_worker() -> None:
    n = get_settings().worker_threads
    if n <= 0 or _threads:
        return
    _stop.clear()
    recovered = recover_stale_runs()
    if recovered:
        log.warning("recovered %d stale runs", recovered)
    for i in range(n):
        t = threading.Thread(target=_loop, name=f"veridrift-worker-{i}", daemon=True)
        t.start()
        _threads.append(t)


def stop_worker() -> None:
    _stop.set()
    for t in _threads:
        t.join(timeout=5)
    _threads.clear()
