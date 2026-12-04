import time

from citycare.twin import knowledge as kg
from citycare.twin.world import load_world


def test_real_study_area_loads_quickly_and_links_up():
    started = time.perf_counter()
    world = load_world()
    elapsed = time.perf_counter() - started

    assert elapsed < 15
    assert len(world.flood_points) == 53
    blocked = kg.blocked_edges(world.graph)
    assert sum(bool(edges) for edges in blocked.values()) > 40
    assert sum(kg.residents_depending_on(world.graph, h["id"]) for h in world.hospitals) > 900_000
