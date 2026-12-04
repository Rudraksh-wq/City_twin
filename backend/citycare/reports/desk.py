"""The coordinator's report desk. Nothing here touches the simulation until `verify`."""

import math

from citycare.llm.provider import Provider
from citycare.reports.extract import CitizenReport, extract, samples
from citycare.reports.gazetteer import KIND_WEIGHT, Gazetteer, Mention
from citycare.reports.models import Candidate, ReportView
from citycare.sim.engine import Engine
from citycare.sim.flood import Status

SOURCE = "citizen report, verified by coordinator"
MAXIMUM = 3
WHOLE_ROAD_EDGES = 12
ROAD_ANCHOR_M = 150
SAME_SPOT_M = 150
NEARBY_BBMP_M = 300


class ReportError(ValueError):
    pass


def metres(a_lon: float, a_lat: float, b_lon: float, b_lat: float) -> float:
    scale = 111_320.0
    return math.hypot((a_lon - b_lon) * scale * math.cos(math.radians(a_lat)),
                      (a_lat - b_lat) * scale)  # fmt: skip


class ReportDesk:
    def __init__(self, gazetteer: Gazetteer, provider: Provider) -> None:
        self.gazetteer, self.provider = gazetteer, provider
        self.reports: dict[str, ReportView] = {}

    def listing(self) -> list[ReportView]:
        return list(self.reports.values())[::-1]

    def read(self, text: str) -> CitizenReport:
        """Extraction only; safe to run away from the tick loop."""
        text = " ".join(text.split())
        if not text:
            raise ReportError("The report is empty")
        return extract(text, self.gazetteer, self.provider)

    def file(self, engine: Engine, found: CitizenReport) -> ReportView:
        sample = any(s["text"] == found.original for s in samples())
        view = ReportView(
            id=f"REP{len(self.reports) + 1:03d}",
            channel="app",
            status="pending",
            received_clock=engine.clock,
            label="Simulated sample" if sample else "Typed in the app",
            candidates=self.suggest(engine, found),
            **found.model_dump(),
        )
        self.reports[view.id] = view
        engine.log("report", f"{view.id}: unverified citizen report received", "warning",
                   report=view.id)  # fmt: skip
        return view

    def suggest(self, engine: Engine, found: CitizenReport) -> list[Candidate]:
        """Places the code finds in the original text come first. Places a model listed, which
        it may have transliterated, are only an extra signal and fill the slots left over."""
        chosen = self.candidates(engine, self.gazetteer.find(found.original))
        if len(chosen) < MAXIMUM and found.places:
            searched = " . ".join([found.original, *found.places])
            for extra in self.candidates(engine, self.gazetteer.find(searched)):
                if len(chosen) == MAXIMUM:
                    break
                if all(metres(extra.lon, extra.lat, c.lon, c.lat) >= SAME_SPOT_M for c in chosen):
                    chosen.append(extra.model_copy(update={"id": f"C{len(chosen) + 1}"}))
        return chosen

    def candidates(self, engine: Engine, mentions: list[Mention]) -> list[Candidate]:
        """Up to three places, best first."""
        points = [m for m in mentions if m.place.kind != "road"]
        scored = []
        for mention in mentions:
            place = mention.place
            confidence = mention.quality * KIND_WEIGHT[place.kind]
            confidence *= 1.0 if mention.words > 1 else 0.85
            lon, lat, edges = place.lon, place.lat, list(place.edges)
            if place.kind == "road" and len(edges) > WHOLE_ROAD_EDGES:
                anchored = self._anchor(engine, edges, points)
                if not anchored:
                    continue
                lon, lat, edges = anchored
            scored.append((round(confidence, 2), place.name, place.kind, lon, lat, edges))
        scored.sort(key=lambda s: (-s[0], s[1]))
        chosen: list[Candidate] = []
        for confidence, name, kind, lon, lat, edges in scored:
            if any(metres(lon, lat, c.lon, c.lat) < SAME_SPOT_M for c in chosen):
                continue
            chosen.append(self._candidate(engine, f"C{len(chosen) + 1}", name, kind, confidence,
                                          lon, lat, edges))  # fmt: skip
            if len(chosen) == MAXIMUM:
                break
        return chosen

    def _anchor(self, engine: Engine, road: list[int], points: list[Mention]):
        """The stretch of a long road beside another named place or a BBMP flood point."""
        network = engine.world.network
        anchors = [(m.place.lon, m.place.lat) for m in points]
        anchors += [(p["lon"], p["lat"]) for p in engine.flood_points.values()]
        for lon, lat in anchors:
            near = sorted(set(network.edges_within(lon, lat, ROAD_ANCHOR_M)) & set(road))
            if near:
                return lon, lat, near
        return None

    def _candidate(self, engine, key, name, kind, confidence, lon, lat, edges) -> Candidate:
        network = engine.world.network
        road = next((str(network.name[e]) for e in edges if network.name[e]), "unnamed road")
        lines = [[(round(float(x), 5), round(float(y), 5)) for x, y in network.coords[e]]
                 for e in edges]  # fmt: skip
        return Candidate(
            id=key, place=name, kind=kind, confidence=confidence, lon=lon, lat=lat, road=road,
            edges=[int(e) for e in edges], lines=lines,
            context=self._context(engine, lon, lat, edges),
        )  # fmt: skip

    def _context(self, engine: Engine, lon: float, lat: float, edges: list[int]) -> list[str]:
        nearest_id, nearest = min(
            engine.flood_points.items(), key=lambda p: metres(lon, lat, p[1]["lon"], p[1]["lat"])
        )
        distance = metres(lon, lat, nearest["lon"], nearest["lat"])
        facts = [f"Simulated flood-window rain nearby: {engine.rain_mm[nearest_id]:.0f} mm"]
        if distance <= NEARBY_BBMP_M:
            facts.append(f"{distance:.0f} m from BBMP flood point {nearest['name']}")
        else:
            facts.append(f"No BBMP flood point within {NEARBY_BBMP_M} m")
        closed = any(engine.factors.get(e) == 0 for e in edges)
        facts.append("Already closed in the twin" if closed else "Open in the twin")
        if distance <= NEARBY_BBMP_M and engine.status[nearest_id] is Status.WATCH:
            facts.append("That flood point is on watch")
        return facts

    def _pending(self, report_id: str) -> ReportView:
        view = self.reports.get(report_id)
        if view is None:
            raise KeyError(report_id)
        if view.status != "pending":
            raise ReportError("That report has already been decided")
        return view

    def locate(self, engine: Engine, report_id: str, lon: float, lat: float) -> ReportView:
        """The coordinator clicked a road."""
        view = self._pending(report_id)
        edges = engine.world.network.edges_within(lon, lat, 25)
        if not edges:
            raise ReportError("No road within 25 m of that point")
        picked = self._candidate(engine, "manual", "Road picked on the map", "manual", None,
                                 lon, lat, edges)  # fmt: skip
        view.candidates = [picked, *(c for c in view.candidates if c.id != "manual")][:MAXIMUM]
        return view

    def verify(self, engine: Engine, report_id: str, candidate_id: str, effect: str) -> ReportView:
        view = self._pending(report_id)
        candidate = next((c for c in view.candidates if c.id == candidate_id), None)
        if candidate is None:
            raise ReportError("Choose one of the suggested roads or click the map")
        view.status, view.verified_candidate, view.effect = "verified", candidate.id, effect
        name = candidate.road if candidate.kind == "manual" else candidate.place
        if effect == "close":
            engine.close_road(candidate.edges, SOURCE, name)
        else:
            engine.slow_road(candidate.edges, SOURCE, name)
        return view

    def reject(self, engine: Engine, report_id: str) -> ReportView:
        view = self._pending(report_id)
        view.status = "rejected"
        engine.log("report", f"{view.id} rejected by coordinator", report=view.id)
        return view
