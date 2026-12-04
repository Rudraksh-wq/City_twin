"""A fixed-step clock for the tick loop.

asyncio's own timers follow the Windows system clock, which moves in steps of about 15.6 ms, so
ticks that should be 100 ms apart arrived 94 or 109 ms apart. `time.sleep` uses a high-resolution
timer, so the wait happens on a thread of its own.
"""

import asyncio
import time
from concurrent.futures import ThreadPoolExecutor


def next_due(due: float, now: float, period: float) -> float:
    """When the next tick is due. A late tick is made up by shorter waits, so the clock does not
    drift; after a stall of more than a period the missed ticks are dropped instead of bunched."""
    due += period
    return now if now - due > period else due


class Pacer:
    def __init__(self) -> None:
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pacer")
        self._due = time.perf_counter()

    async def wait(self, period: float) -> None:
        now = time.perf_counter()
        self._due = next_due(self._due, now, period)
        delay = max(self._due - now, 0.0)
        await asyncio.get_running_loop().run_in_executor(self._pool, time.sleep, delay)

    def close(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
