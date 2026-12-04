import asyncio
import time

from citycare.api.pacing import Pacer, next_due


def test_a_late_tick_does_not_shift_the_clock():
    assert next_due(10.0, 10.04, 0.1) == 10.1
    assert next_due(10.0, 10.15, 0.1) == 10.1  # 50 ms late: the next one follows at once


def test_a_long_stall_drops_ticks_instead_of_bunching_them():
    assert next_due(10.0, 12.0, 0.1) == 12.0


def test_the_wait_is_precise():
    async def run() -> list[float]:
        pacer, marks = Pacer(), []
        for _ in range(21):
            await pacer.wait(0.02)
            marks.append(time.perf_counter())
        pacer.close()
        return marks

    marks = asyncio.run(run())

    # Twenty periods of 20 ms. The old timer's steps of 15.6 ms could not keep this.
    assert abs((marks[-1] - marks[0]) - 0.4) < 0.05
