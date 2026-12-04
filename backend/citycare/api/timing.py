"""Timing of every simulation tick, kept for the benchmark and the development overlay.

Compute time and the gap between ticks are separate: a tick can be quick and still start late.
"""

import gc
import time
from collections import deque

KEEP = 20_000  # ticks, a little over half an hour


class TickLog:
    def __init__(self) -> None:
        self.rows: deque[dict] = deque(maxlen=KEEP)
        self.count = 0
        self._previous: float | None = None
        self._started = 0.0
        self._gc_started = 0.0
        self._gc_ms = 0.0

    def watch_gc(self) -> None:
        gc.callbacks.append(self._on_gc)

    def close(self) -> None:
        if self._on_gc in gc.callbacks:
            gc.callbacks.remove(self._on_gc)

    def _on_gc(self, phase: str, info: dict) -> None:
        if phase == "start":
            self._gc_started = time.perf_counter()
        else:
            self._gc_ms += (time.perf_counter() - self._gc_started) * 1000

    def idle(self) -> None:
        """The clock is stopped, so the next tick has no meaningful gap."""
        self._previous = None

    def begin(self) -> None:
        self._started = time.perf_counter()
        self._gc_ms = 0.0
        self._cpu = time.thread_time()

    def end(self, step_ms: float, planning: bool) -> None:
        now = time.perf_counter()
        self.count += 1
        gap = None if self._previous is None else (self._started - self._previous) * 1000
        self._previous = self._started
        self.rows.append(
            {
                "n": self.count,
                "compute_ms": round((now - self._started) * 1000, 3),
                "step_ms": round(step_ms, 3),
                "cpu_ms": round((time.thread_time() - self._cpu) * 1000, 3),
                "gap_ms": None if gap is None else round(gap, 3),
                "gc_ms": round(self._gc_ms, 3),
                "planning": planning,
            }
        )

    def after(self, n: int) -> list[dict]:
        return [row for row in self.rows if row["n"] > n]
