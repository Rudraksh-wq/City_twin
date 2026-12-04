"""Time-stepped live simulation: rain, closures, calls, ambulances and hospital beds.

Deterministic for a given seed and sequence of actions. Roads are only re-analysed when they
change, and that work is spread over several ticks. When a plan is approved the run is forked: a
copy without the plan sees the same rain and calls, and impact figures compare the two.
"""

import copy
import random
from datetime import datetime, timedelta
from functools import cached_property

import numpy as np

from citycare.data.hospitals import load_beds
from citycare.data.paths import load_config, raw_path
from citycare.sim import access, catchment, flood, optimizer, surge, travel
from citycare.sim.demand import arrivals_per_hour, discharge_probability
from citycare.sim.flood import Status
from citycare.sim.planning import PlanInputs, build_plan
from citycare.sim.redundancy import access_score
from citycare.sim.scenario import Scenario
from citycare.sim.state import AmbulanceState, Call, HospitalState, Plan
from citycare.twin import knowledge as kg
from citycare.twin import seed as seeding
from citycare.twin.repository import TwinRepository
from citycare.twin.world import World

AVAILABLE = ("idle", "repositioning")
FULL_AT = 0.9


SNAPSHOT_EVENTS = 40  # older events are not resent to a page that reconnects


class Engine:
    crew_hold_seconds = load_config("driver")["crew_hold_seconds"]

    def __init__(self, world: World, scenario: Scenario, seed: int | None = None) -> None:
        self.world = world
        self.scenario = scenario
        self.settings = load_config("simulation")
        self.config = self.settings["engine"]
        self.flood_config = load_config("flood")
        self.seed = self.settings["seed"] if seed is None else seed
        # Calls and hospital demand have separate streams so a plan cannot shift the calls.
        self.rng = np.random.default_rng((self.seed, 1))
        self.random = random.Random(self.seed)
        self.baseline: Engine | None = None
        self.silent = False

        network = world.network
        self.speeds = travel.base_speeds_kmh(network, load_config("traffic_calibration"))
        self.dry_seconds = travel.edge_seconds(network, self.speeds)
        self.router = travel.Router(network, self.dry_seconds)
        self.dry_router = self.router  # the same roads with no water on them

        self._init_state()
        self._init_flood()
        self._init_analysis()
        _ = self.candidate_sites  # built while loading, not on the first plan

    # Set-up

    def _init_state(self) -> None:
        repository = TwinRepository()
        rows = load_beds(raw_path("hospitals_beds"))
        seeding.seed(repository, rows, seeding.load_wards(), self.scenario.hours[0])
        redundancy = load_config("redundancy")
        self.hospitals: dict[str, HospitalState] = {}
        for h in repository.hospitals():
            node = kg.hospital_road_node(self.world.graph, h.id)
            self.hospitals[h.id] = HospitalState(
                id=h.id, name=h.name, lat=h.lat, lon=h.lon, category=h.category,
                total_beds=h.total_beds, icu_beds=h.icu_beds, occupied_beds=h.occupied_beds,
                occupied_icu=h.occupied_icu, capacity_label=h.capacity_label,
                capacity_source=h.capacity_source, node=node,
                access_routes=access_score(self.world.network, node, redundancy).routes,
            )  # fmt: skip
        self.ambulances: dict[str, AmbulanceState] = {}
        for a in repository.ambulances():
            node = self.hospitals[a.base_hospital_id].node
            self.ambulances[a.id] = AmbulanceState(a.id, node, node, node)
        repository.close()

    def _init_flood(self) -> None:
        low = [tuple(f["geometry"]["coordinates"]) for f in self.world.low_lying]
        stations = self.scenario.points or load_config("datasets")["rain_points"]
        self.blocked = kg.blocked_edges(self.world.graph)
        self.flood_points: dict[str, dict] = {}
        for feature in self.world.flood_points:
            properties = feature["properties"]
            lon, lat = feature["geometry"]["coordinates"]
            point = {"layer": properties["layer"], "lat": lat, "lon": lon}
            nearest = min(
                (s for s in stations if s in self.scenario.rain),
                key=lambda s: (stations[s]["lat"] - lat) ** 2 + (stations[s]["lon"] - lon) ** 2,
            )
            self.flood_points[properties["id"]] = {
                **point,
                "id": properties["id"],
                "name": properties["name"],
                "station": nearest,
                "threshold_mm": flood.threshold_mm(point, low, self.flood_config),
            }
        self.status = dict.fromkeys(self.flood_points, Status.NORMAL)
        self.rain_mm = dict.fromkeys(self.flood_points, 0.0)
        self.what_if_mm_per_hour = 0.0
        self.what_if_extra: dict[str, float] = {}
        self.reported: dict[int, str] = {}
        self.slowed: dict[int, str] = {}
        self.factors: dict[int, float] = {}

    def _init_analysis(self) -> None:
        self.time_s = 0.0
        self.ticks = 0
        self.calls: list[Call] = []
        self.pending: list[Call] = []
        self.call_count = 0
        self.events: list[dict] = []
        self.divert: set[str] = set()
        self.plan: Plan | None = None
        self.forked_s = 0.0
        self.completed = 0
        self.response_seconds: list[float] = []
        self.demand = catchment.demand_points(self.world.graph)
        self.beds = np.array([h.total_beds for h in self.hospitals.values()])
        self.nodes = [h.node for h in self.hospitals.values()]
        self.wards = access.ward_arrays(self.world.graph)
        self.ward_of_node = {int(n): w for w, (nodes, _) in self.wards.items() for n in nodes}
        for point in self.flood_points.values():
            node = self.world.network.nearest_node(point["lon"], point["lat"])
            point["ward"] = self.ward_of_node.get(node)
        self.dry_access = self._access()
        self.dry_catchment = self._catchment()
        self.ratios = np.ones(len(self.hospitals))
        self.ward_lost: dict[str, int] = {}
        self.outlooks: list[surge.Outlook] = []
        self._flagged: set[str] = set()
        self._full: set[tuple[str, str]] = set()
        self._analysis_queue: list[tuple[int, bool]] = []
        self._analysis_stage = 0
        self._new_events: list[dict] = []
        self._changed_routes: set[str] = set()
        self._changed_flood: set[str] = set()
        self._sent_hospitals: dict[str, tuple[int, int]] = {}
        self._wards_changed = False
        self._refresh_outlooks()

    def _access(self) -> dict[str, float]:
        limit = self.config["access_minutes"] * 60
        return access.reachable_share(self.router, self.wards, self.nodes, limit)

    def _catchment(self) -> np.ndarray:
        minutes = self.settings["surge"]["gravity_minutes"]
        return catchment.catchments(self.router, self.nodes, self.beds, self.demand, minutes)

    # Clock and rain

    @property
    def rain_hour(self) -> float:
        return self.scenario.rain_hour(self.time_s)

    @property
    def clock(self) -> str:
        return self.clock_at(self.time_s)

    def clock_at(self, sim_seconds: float) -> str:
        """The replay clock at a moment of simulated time."""
        start = datetime.fromisoformat(self.scenario.hours[0])
        hours = self.scenario.rain_hour(sim_seconds)
        return (start + timedelta(hours=hours)).isoformat(timespec="minutes")

    def station_rain(self, station: str) -> float:
        """Rain in the flood window, including any what-if rain."""
        window = self.flood_config["window_hours"]
        recorded = flood.accumulation(self.scenario.rain[station], self.rain_hour, window)
        added = self.what_if_mm_per_hour * window + self.what_if_extra.get(station, 0.0)
        return recorded + added

    def mean_rain(self) -> float:
        return float(np.mean([self.station_rain(s) for s in self.scenario.rain]))

    # Events

    def log(self, kind: str, message: str, severity: str = "info", **data) -> dict | None:
        if self.silent:
            return None
        event = {
            "id": len(self.events) + 1,
            "sim_time": self.clock,
            "kind": kind,
            "severity": severity,
            "message": message,
            "data": data,
        }
        self.events.append(event)
        self._new_events.append(event)
        return event

    # Roads

    def _update_flood(self) -> None:
        rain = {s: self.station_rain(s) for s in self.scenario.rain}
        for key, point in self.flood_points.items():
            self.rain_mm[key] = rain[point["station"]]
            new = flood.next_status(
                self.status[key], rain[point["station"]], point["threshold_mm"], self.flood_config
            )
            if new is self.status[key]:
                continue
            old, self.status[key] = self.status[key], new
            self._changed_flood.add(key)
            if new is Status.CLOSED:
                self.log("flood_closed", f"{point['name']} closed by water", "critical", flood=key)
            elif old is Status.CLOSED:
                self.log("flood_reopened", f"{point['name']} reopened", flood=key)
        self._apply_roads()

    def _apply_roads(self) -> None:
        factors = flood.edge_factors(self.status, self.blocked, self.flood_config)
        for edge in self.slowed:
            factors[edge] = min(factors.get(edge, 1.0), self.config["verified_slow_factor"])
        factors.update(dict.fromkeys(self.reported, 0.0))
        if factors == self.factors:
            return
        self.factors = factors
        self.router = travel.Router(
            self.world.network, travel.edge_seconds(self.world.network, self.speeds, factors)
        )
        self._analysis_queue = [(n, towards) for n in self.nodes for towards in (False, True)]
        self._analysis_stage = 1
        self._reroute_blocked()
        if self.baseline:
            self.baseline.router, self.baseline.factors = self.router, factors
            self.baseline._reroute_blocked()

    def _reroute_blocked(self) -> None:
        closed = {e for e, f in self.factors.items() if f == 0}
        for ambulance in self.ambulances.values():
            ahead = ambulance.path[ambulance.leg + 1 :]
            if ambulance.moving and any(e in closed for e in ahead):
                self._reroute(ambulance)

    def close_road(self, edges: list[int], source: str, name: str) -> None:
        """A closure that did not come from the rain model, such as a verified report."""
        self.reported.update(dict.fromkeys(edges, source))
        self.log("road_closed", f"{name} closed: {source}", "critical", edges=edges, name=name)
        self._apply_roads()

    def slow_road(self, edges: list[int], source: str, name: str) -> None:
        self.slowed.update(dict.fromkeys(edges, source))
        self.log("road_slowed", f"{name} slowed: {source}", "warning", edges=edges, name=name)
        self._apply_roads()

    def set_what_if(
        self, mm_per_hour: float, extra: dict[str, float] | None = None, described: str = ""
    ) -> None:
        """Add rain that did not happen. `extra` is millimetres per rain point."""
        self.what_if_mm_per_hour, self.what_if_extra = mm_per_hour, extra or {}
        if self.baseline:
            self.baseline.what_if_mm_per_hour = mm_per_hour
            self.baseline.what_if_extra = self.what_if_extra
        if mm_per_hour or extra:
            described = described or f"{mm_per_hour:g} mm/h extra rain"
            self.log("what_if", f"Simulated what-if: {described}", "warning")
        else:
            self.log("what_if", "What-if rain cleared")
        self._update_flood()

    def update_rain(self, scenario: Scenario) -> None:
        """New observations for the same rain points (live mode)."""
        self.scenario = scenario
        if self.baseline:
            self.baseline.scenario = scenario
        self._update_flood()

    # Ambulances

    def _start_node(self, ambulance: AmbulanceState) -> int:
        """Where a new route can begin: the end of the edge being driven, if any."""
        if ambulance.moving and ambulance.fraction > 0:
            return int(self.world.network.edge_v[ambulance.path[ambulance.leg]])
        return ambulance.node

    def _lead_seconds(self, ambulance: AmbulanceState) -> float:
        if not (ambulance.moving and ambulance.fraction > 0):
            return 0.0
        edge = ambulance.path[ambulance.leg]
        seconds = self.router.seconds[edge]
        if not np.isfinite(seconds):
            seconds = 2 * self.dry_seconds[edge]
        return float((1 - ambulance.fraction) * seconds)

    def _drive(self, ambulance: AmbulanceState, target: int) -> bool:
        """Point the ambulance at a node. Returns False if no open route exists."""
        path = self.router.path(self._start_node(ambulance), target)
        ambulance.target_node = target
        if path is None:
            return False
        if ambulance.moving and ambulance.fraction > 0:
            path = [ambulance.path[ambulance.leg], *path]
        else:
            ambulance.fraction = 0.0
        ambulance.path, ambulance.leg = path, 0
        self._changed_routes.add(ambulance.id)
        return True

    def _reroute(self, ambulance: AmbulanceState) -> None:
        if self._drive(ambulance, ambulance.target_node):
            self.log("reroute", f"{ambulance.id} rerouted around closed road", "warning",
                     ambulance=ambulance.id)  # fmt: skip
        elif ambulance.status == "to_hospital":
            self._send_to_hospital(ambulance)

    def _advance(self, ambulance: AmbulanceState, seconds: float) -> bool:
        """Move along the path. Returns True once the target is reached."""
        network = self.world.network
        while seconds > 0 and ambulance.moving:
            edge = ambulance.path[ambulance.leg]
            needed = self.router.seconds[edge]
            if not np.isfinite(needed):
                if ambulance.fraction == 0:
                    if not self._drive(ambulance, ambulance.target_node):
                        return False
                    continue
                needed = 2 * self.dry_seconds[edge]  # finish the stretch already entered
            remaining = (1 - ambulance.fraction) * needed
            if seconds >= remaining:
                seconds -= remaining
                ambulance.node = int(network.edge_v[edge])
                ambulance.leg += 1
                ambulance.fraction = 0.0
            else:
                ambulance.fraction += seconds / needed
                seconds = 0.0
        return not ambulance.moving and ambulance.node == ambulance.target_node

    def _choose_hospital(self, node: int, call: Call, exclude: set[str]) -> HospitalState | None:
        times = self.router.tree(node)[0]
        accepts = self.config["call_types"][call.kind]["accepts"]
        reachable = [
            h for h in self.hospitals.values() if np.isfinite(times[h.node]) and h.id not in exclude
        ]
        suitable = [h for h in reachable if h.category in accepts] or reachable
        if self.plan:
            # With an approved plan, dispatch also looks at beds and relieves flagged hospitals.
            nearest = min((times[h.node] for h in suitable), default=0.0)
            limit = nearest + 60 * self.config["divert_max_extra_minutes"]
            spare = [h for h in suitable if h.free(call.needs_icu) > 0 and h.id not in self.divert
                     and times[h.node] <= limit]  # fmt: skip
            suitable = spare or suitable
        return min(suitable, key=lambda h: times[h.node], default=None)

    def _send_to_hospital(self, ambulance: AmbulanceState, exclude: set[str] | None = None) -> None:
        start = self._start_node(ambulance)
        hospital = self._choose_hospital(start, ambulance.call, exclude or set())
        chosen = self.hospitals.get(ambulance.preferred_id or "")
        usable = chosen is not None and chosen.id not in (exclude or set())
        if usable and np.isfinite(self.router.tree(start)[0][chosen.node]):
            hospital = chosen
        ambulance.status = "to_hospital"
        if hospital is None:
            ambulance.destination_id = None
            return
        ambulance.destination_id = hospital.id
        self._drive(ambulance, hospital.node)

    def _admit(self, ambulance: AmbulanceState) -> None:
        hospital = self.hospitals[ambulance.destination_id]
        call = ambulance.call
        icu = call.needs_icu and hospital.free(True) > 0
        if not icu and hospital.free(False) <= 0:
            hospital.turned_away += 1
            self.log("diverted", f"{ambulance.id} turned away: {hospital.name} full", "critical",
                     hospital=hospital.id)  # fmt: skip
            self._send_to_hospital(ambulance, {hospital.id})
            return
        if icu:
            hospital.occupied_icu += 1
        else:
            hospital.occupied_beds += 1
        hospital.capacity_updated_s = self.time_s
        self.completed += 1
        self.log("admission", f"{ambulance.id} delivered a {call.kind} patient to {hospital.name}",
                 hospital=hospital.id)  # fmt: skip
        ambulance.status = "handover"
        ambulance.timer_s = self.config["handover_seconds"]

    def _step_ambulance(self, ambulance: AmbulanceState, seconds: float) -> None:
        if ambulance.status == "idle":
            return
        if ambulance.status in ("on_scene", "handover"):
            ambulance.timer_s -= seconds
            hold = self.crew_hold_seconds if ambulance.crewed else 0
            if ambulance.timer_s > -hold:
                return
            if ambulance.status == "on_scene":
                self._send_to_hospital(ambulance)
            else:
                self.release_patient(ambulance)
            return
        if ambulance.status == "to_hospital" and ambulance.destination_id is None:
            self._send_to_hospital(ambulance)
            return
        if not self._advance(ambulance, seconds):
            return
        ambulance.path, ambulance.leg = [], 0
        self._changed_routes.add(ambulance.id)
        if ambulance.status == "to_incident":
            ambulance.status = "on_scene"
            ambulance.timer_s = self.config["on_scene_seconds"]
            ambulance.call.arrived_s = self.time_s
            self.response_seconds.append(self.time_s - ambulance.call.created_s)
        elif ambulance.status == "to_hospital":
            self._admit(ambulance)
        else:
            ambulance.status = "idle"

    def release_patient(self, ambulance: AmbulanceState) -> None:
        """The handover is over: free the ambulance and send it back to wait."""
        ambulance.call, ambulance.destination_id = None, None
        ambulance.status = "repositioning"
        self._drive(ambulance, ambulance.base_node)

    def leave_scene(self, ambulance: AmbulanceState) -> None:
        self._send_to_hospital(ambulance)

    def choose_destination(self, ambulance: AmbulanceState, hospital_id: str) -> None:
        """A person picked the hospital. Applied now if the patient is on board, else later."""
        ambulance.preferred_id = hospital_id
        if ambulance.status == "to_hospital":
            ambulance.destination_id = hospital_id
            self._drive(ambulance, self.hospitals[hospital_id].node)

    # Calls

    def _new_calls(self, seconds: float) -> None:
        nodes, residents = self.demand
        rain = self.mean_rain()
        per_hour = self.config["calls_per_100k_per_hour"] * residents.sum() / 100_000
        per_hour *= 1 + self.config["call_rain_uplift_at_50mm"] * rain / 50
        for _ in range(int(self.rng.poisson(per_hour * seconds / 3600))):
            self.add_call()

    def _boost(self, weights: np.ndarray, wards: set) -> None:
        """Raise demand weights inside the given wards."""
        for ward in wards:
            if ward in self.wards:
                inside = np.isin(self.demand[0], self.wards[ward][0])
                weights[inside] *= self.config["flooded_ward_call_weight"]

    def add_call(self, node: int | None = None, kind: str | None = None) -> Call:
        nodes, residents = self.demand
        if node is None:
            weights = residents.copy()
            wet = {p["ward"] for k, p in self.flood_points.items()
                   if self.status[k] is Status.CLOSED}  # fmt: skip
            self._boost(weights, wet)
            node = int(self.rng.choice(nodes, p=weights / weights.sum()))
        types = self.config["call_types"]
        kind = kind or self.random.choices(list(types), [t["share"] for t in types.values()])[0]
        self.call_count += 1
        ward = self.ward_of_node[node]
        call = Call(
            id=f"C{self.call_count:03d}", node=node, ward=ward, kind=kind,
            needs_icu=self.random.random() < types[kind]["icu"], created_s=self.time_s,
        )  # fmt: skip
        self.calls.append(call)
        self.pending.append(call)
        name = self.world.graph.node(ward)["ward_name"]
        self.log("call", f"{call.id}: {kind} call in {name}", ward=ward, node=node)
        return call

    def _dispatch(self) -> None:
        for call in list(self.pending):
            free = [a for a in self.ambulances.values() if a.status in AVAILABLE]
            if not free:
                return
            times = self.router.tree(call.node, towards=True)[0]
            eta = {a.id: times[self._start_node(a)] + self._lead_seconds(a) for a in free}
            best = min(free, key=lambda a: eta[a.id])
            if not np.isfinite(eta[best.id]):
                continue
            self.pending.remove(call)
            call.ambulance_id = best.id
            best.call, best.status = call, "to_incident"
            best.reported, best.preferred_id = None, None
            self._drive(best, call.node)
            self.log("dispatch", f"{best.id} to {call.id}, {eta[best.id] / 60:.0f} min",
                     ambulance=best.id, call=call.id)  # fmt: skip

    # Hospitals

    def _redirected(self, arrivals: np.ndarray) -> np.ndarray:
        """Send part of a relieved hospital's arrivals to hospitals with room."""
        states = list(self.hospitals.values())
        relieved = np.array([h.id in self.divert for h in states])
        if not relieved.any():
            return arrivals
        moved = np.where(relieved, arrivals * self.config["divert_fraction"], 0.0)
        ceiling = self.config["receiver_ceiling"]
        room = np.array([max(0.0, ceiling - h.occupancy) * h.total_beds for h in states])
        room[relieved | (self.ratios <= 0)] = 0.0
        if room.sum() == 0:
            return arrivals
        return arrivals - moved + moved.sum() * room / room.sum()

    def _hospital_demand(self, seconds: float) -> None:
        demand = self.settings["demand"]
        hours = seconds / 3600 * self.scenario.rain_hours_per_sim_hour
        ratios = np.clip(self.ratios, 0, self.settings["surge"]["maximum_ratio"])
        expected = self._redirected(arrivals_per_hour(self.beds, ratios, self.mean_rain(), demand))
        leaving = discharge_probability(hours, demand)
        share = self.config["background_icu_share"]
        for index, hospital in enumerate(self.hospitals.values()):
            # One stream per hospital and tick keeps the plan and no-plan runs comparable.
            rng = np.random.default_rng((self.seed, 2, self.ticks, index))
            before = (hospital.occupied_beds, hospital.occupied_icu)
            hospital.occupied_beds -= int(rng.binomial(hospital.occupied_beds, leaving))
            hospital.occupied_icu -= int(rng.binomial(hospital.occupied_icu, leaving))
            arriving = int(rng.poisson(expected[index] * hours))
            icu = int(rng.binomial(arriving, share))
            for count, is_icu in ((icu, True), (arriving - icu, False)):
                admitted = min(count, hospital.free(is_icu))
                hospital.turned_away += count - admitted
                if is_icu:
                    hospital.occupied_icu += admitted
                else:
                    hospital.occupied_beds += admitted
            if (hospital.occupied_beds, hospital.occupied_icu) != before:
                hospital.capacity_updated_s = self.time_s
            self._watch_capacity(hospital)

    def _watch_capacity(self, hospital: HospitalState) -> None:
        for kind, value in (("beds", hospital.occupancy), ("ICU", hospital.icu_occupancy)):
            key = (hospital.id, kind)
            if value >= FULL_AT and key not in self._full:
                self._full.add(key)
                self.log("capacity", f"{hospital.name}: {kind} {value:.0%} full", "warning",
                         hospital=hospital.id)  # fmt: skip
            elif value < FULL_AT - 0.05:
                self._full.discard(key)

    def er_inputs(self, hospital_id: str) -> dict:
        """What the emergency room view needs from the twin right now. Raises KeyError."""
        demand = self.settings["demand"]
        index = list(self.hospitals).index(self.hospitals[hospital_id].id)
        ratios = np.clip(self.ratios, 0, self.settings["surge"]["maximum_ratio"])
        now = self._redirected(arrivals_per_hour(self.beds, ratios, self.mean_rain(), demand))
        dry = arrivals_per_hour(self.beds, 1.0, 0.0, demand)
        hospital = self.hospitals[hospital_id]
        return {
            "hospital_id": hospital_id,
            "total_beds": hospital.total_beds,
            "multiplier": float(now[index] / dry[index]),
            "free_inpatient_beds": hospital.free(False),
            "discharges_per_hour": hospital.occupied_beds / demand["average_stay_hours"],
        }

    # Analysis

    def _continue_analysis(self) -> None:
        """A little work per tick: shortest-path trees first, then access, then catchments."""
        batch = self.config["analysis_trees_per_tick"]
        if self._analysis_queue:
            for node, towards in self._analysis_queue[:batch]:
                self.router.tree(node, towards)
            del self._analysis_queue[:batch]
        elif self._analysis_stage == 1:
            self._analyse_access()
            self._analysis_stage = 2
        elif self._analysis_stage == 2:
            self._analyse_catchments()
            self._analysis_stage = 0

    @property
    def analysing(self) -> bool:
        return bool(self._analysis_queue) or self._analysis_stage != 0

    def finish_analysis(self) -> None:
        """Run any outstanding analysis now."""
        self._analysis_queue, self._analysis_stage = [], 0
        self._analyse_access()
        self._analyse_catchments()

    def _analyse_access(self) -> None:
        lost = access.residents_losing_access(self.world.graph, self.dry_access, self._access())
        if lost == self.ward_lost:
            return
        newly = sorted(set(lost) - set(self.ward_lost))
        self.ward_lost, self._wards_changed = lost, True
        if newly:
            total = sum(lost.values())
            self.log(
                "access",
                f"{len(lost)} wards, about {total:,} residents, beyond "
                f"{self.config['access_minutes']:g} min of a hospital",
                "warning",
                wards=newly,
            )

    def _analyse_catchments(self) -> None:
        self.ratios = surge.catchment_ratios(self._catchment(), self.dry_catchment)
        self._refresh_outlooks()

    def _refresh_outlooks(self) -> None:
        loads = [
            surge.HospitalLoad(
                h.id, h.name, h.lat, h.lon, h.total_beds, h.occupancy, h.access_routes
            )  # fmt: skip
            for h in self.hospitals.values()
        ]
        wet = [(p["lon"], p["lat"]) for k, p in self.flood_points.items()
               if self.status[k] >= Status.CLOSING]  # fmt: skip
        closed = np.mean([s is Status.CLOSED for s in self.status.values()])
        outlooks = surge.assess(
            loads, self.ratios, self.mean_rain(), float(closed), wet, self.settings
        )
        self.outlooks = outlooks
        for outlook in outlooks:
            if outlook.hidden_surge and outlook.hospital_id not in self._flagged:
                self._flagged.add(outlook.hospital_id)
                self.log(
                    "hidden_surge",
                    f"{outlook.name} is dry but predicted at {outlook.predicted:.0%} of beds "
                    f"in {self.settings['forecaster']['horizon_hours']} h from rerouted demand",
                    "critical",
                    hospital=outlook.hospital_id,
                )

    # Plans

    @cached_property
    def candidate_sites(self) -> tuple[int, ...]:
        """Where an idle ambulance may wait. Roads closing does not change the list."""
        return tuple(optimizer.candidate_sites(self.world.network, self.world.graph, self.nodes))

    def plan_inputs(self) -> PlanInputs:
        nodes, residents = self.demand
        weights = residents.copy()
        self._boost(weights, set(self.ward_lost))
        fleet = list(self.ambulances.values())
        flag = self.settings["surge"]["capacity_flag"]
        return PlanInputs(
            plan_id=f"P{self.ticks}",
            router=self.router,
            fleet=tuple(a.id for a in fleet),
            positions=tuple(self._start_node(a) for a in fleet),
            candidates=self.candidate_sites,
            nodes=nodes,
            weights=weights,
            limit_seconds=self.settings["optimizer"]["coverage_minutes"] * 60,
            relieve=tuple(
                o.hospital_id for o in self.outlooks if o.hidden_surge or o.predicted >= flag
            ),
        )

    def propose_plan(self) -> Plan:
        return build_plan(self.plan_inputs())

    def _fork(self) -> "Engine":
        """A silent copy of the run that never gets a plan."""
        twin = copy.copy(self)
        twin.hospitals, twin.ambulances, twin.calls, twin.pending = copy.deepcopy(
            (self.hospitals, self.ambulances, self.calls, self.pending)
        )
        twin.rng, twin.random = copy.deepcopy((self.rng, self.random))
        twin.response_seconds, twin._full = list(self.response_seconds), set(self._full)
        twin.divert, twin.plan, twin.baseline, twin.silent = set(), None, None, True
        for ambulance in twin.ambulances.values():
            ambulance.crewed, ambulance.preferred_id = False, None  # the crew is not repeated
        twin._changed_routes, twin.events, twin._new_events = set(), [], []
        return twin

    def apply_plan(self, plan: Plan) -> None:
        if self.baseline is None:
            self.baseline, self.forked_s = self._fork(), self.time_s
        self.plan = plan
        self.divert = set(plan.divert)
        self.log("plan_approved", "Plan approved by coordinator", plan=plan.id)
        for ambulance in self.ambulances.values():
            ambulance.base_node = plan.sites.get(ambulance.id, ambulance.base_node)
            if ambulance.status in AVAILABLE:
                ambulance.status = "repositioning"
                self._drive(ambulance, ambulance.base_node)

    # Ticking

    def step(self, seconds: float) -> dict:
        """Advance simulated time and return only what changed."""
        self.time_s += seconds
        self.ticks += 1
        self._update_flood()
        self._continue_analysis()
        self._operate(seconds)
        if self.baseline:
            self._sync_baseline()
            self.baseline._operate(seconds)
        if self.ticks % self.config["analysis_interval_ticks"] == 0:
            self._refresh_outlooks()
        return self.diff()

    def _operate(self, seconds: float) -> None:
        """Everything that happens on the roads and wards during one tick."""
        self._hospital_demand(seconds)
        self._new_calls(seconds)
        for ambulance in self.ambulances.values():
            self._step_ambulance(ambulance, seconds)
        self._dispatch()

    def _sync_baseline(self) -> None:
        twin = self.baseline
        twin.time_s, twin.ticks = self.time_s, self.ticks
        twin.status, twin.rain_mm, twin.ratios = self.status, self.rain_mm, self.ratios
        twin.what_if_mm_per_hour = self.what_if_mm_per_hour

    def minutes_saved(self) -> float:
        """Waiting time without the plan minus with it, over calls still open at approval or
        raised since. A call not yet reached counts its wait so far."""
        if not self.baseline:
            return 0.0

        def waits(run: "Engine") -> dict[str, float]:
            return {
                c.id: (run.time_s if c.arrived_s is None else c.arrived_s) - c.created_s
                for c in run.calls
                if c.arrived_s is None or c.arrived_s >= self.forked_s
            }

        actual, without = waits(self), waits(self.baseline)
        return sum(without[k] - actual[k] for k in actual.keys() & without.keys()) / 60

    @property
    def finished(self) -> bool:
        limit = self.scenario.duration_seconds
        return limit is not None and self.time_s >= limit

    # Views

    def impact(self) -> dict:
        flag = self.settings["surge"]["capacity_flag"]
        kept = 0
        if self.baseline:
            kept = sum(
                h.occupancy <= flag < self.baseline.hospitals[h.id].occupancy
                for h in self.hospitals.values()
            )
        responses = self.response_seconds
        return {
            "wards_losing_access": len(self.ward_lost),
            "residents_losing_access": sum(self.ward_lost.values()),
            "ambulance_minutes_saved": round(self.minutes_saved(), 1),
            "hospitals_kept_below_capacity": int(kept),
            "calls": self.call_count,
            "calls_waiting": len(self.pending),
            "patients_delivered": self.completed,
            "mean_response_minutes": round(sum(responses) / len(responses) / 60, 1)
            if responses
            else None,
        }

    def position(self, ambulance: AmbulanceState) -> tuple[float, float, float]:
        """Longitude, latitude and the fraction of the current route already driven."""
        network = self.world.network
        if not ambulance.moving:
            lon, lat = network.lonlat[ambulance.node]
            return float(lon), float(lat), 1.0
        edge = ambulance.path[ambulance.leg]
        coords = np.asarray(network.coords[edge], dtype=float)
        steps = np.hypot(*np.diff(coords, axis=0).T)
        reached = np.concatenate([[0], np.cumsum(steps)])
        along = ambulance.fraction * reached[-1]
        lon, lat = (np.interp(along, reached, coords[:, i]) for i in (0, 1))
        lengths = network.length_m[ambulance.path]
        done = lengths[: ambulance.leg].sum() + ambulance.fraction * lengths[ambulance.leg]
        return float(lon), float(lat), float(done / lengths.sum())

    def route(self, ambulance: AmbulanceState) -> list[list[float]]:
        return [[round(x, 5), round(y, 5)] for x, y in self.router.path_coords(ambulance.path)]

    def ambulance_view(self, ambulance: AmbulanceState) -> dict:
        lon, lat, progress = self.position(ambulance)
        crew = {"crew": ambulance.reported} if ambulance.reported else {}
        return {
            **crew,
            "id": ambulance.id,
            "lon": round(lon, 5),
            "lat": round(lat, 5),
            "progress": round(progress, 4),
            "status": ambulance.status,
            "destination_id": ambulance.destination_id,
        }

    def hospital_state(self, hospital: HospitalState) -> dict:
        """The part of a hospital that changes. The rest is served once by `static_view`."""
        return {
            "id": hospital.id,
            "occupied_beds": hospital.occupied_beds,
            "occupied_icu": hospital.occupied_icu,
        }

    def flood_view(self, key: str) -> dict:
        threshold = self.flood_points[key]["threshold_mm"]
        return {
            "id": key,
            "status": self.status[key].name.lower(),
            "mm_to_close": round(flood.mm_to_close(self.rain_mm[key], threshold), 1),
        }

    def diff(self) -> dict:
        changed = []
        for hospital in self.hospitals.values():
            now = (hospital.occupied_beds, hospital.occupied_icu)
            if self._sent_hospitals.get(hospital.id) != now:
                self._sent_hospitals[hospital.id] = now
                changed.append(self.hospital_state(hospital))
        out = {
            "time_s": round(self.time_s, 2),
            "clock": self.clock,
            "rain_hour": round(self.rain_hour, 3),
            "rain_mm": round(self.mean_rain(), 1),
            "ambulances": [self.ambulance_view(a) for a in self.ambulances.values()],
            "routes": {i: self.route(self.ambulances[i]) for i in sorted(self._changed_routes)},
            "hospitals": changed,
            "flood": [self.flood_view(k) for k in sorted(self._changed_flood)],
            "events": self._new_events,
            "impact": self.impact(),
        }
        if self._wards_changed:
            out["wards"] = self.ward_lost
        self._new_events, self._changed_routes, self._changed_flood = [], set(), set()
        self._wards_changed = False
        return out

    def static_view(self) -> dict:
        """Everything about hospitals and flood points that never changes during a run."""
        coords = self.world.network.coords
        hospital_fields = ("id", "name", "category", "total_beds", "icu_beds", "capacity_label",
                           "capacity_source", "access_routes")  # fmt: skip
        return {
            "hospitals": [
                {
                    **{f: getattr(h, f) for f in hospital_fields},
                    "lat": round(h.lat, 5),
                    "lon": round(h.lon, 5),
                }  # fmt: skip
                for h in self.hospitals.values()
            ],
            "flood_points": [
                {
                    "id": key,
                    "name": p["name"],
                    "layer": p["layer"],
                    "threshold_mm": p["threshold_mm"],
                    "lat": round(p["lat"], 5),
                    "lon": round(p["lon"], 5),
                }  # fmt: skip
                for key, p in self.flood_points.items()
            ],
            "flood_roads": {
                key: [
                    [[round(float(x), 5), round(float(y), 5)] for x, y in coords[e]]
                    for e in self.blocked.get(key, [])
                ]
                for key in self.flood_points
            },
        }

    def snapshot(self) -> dict:
        """What changes during a run. See `static_view` for the rest."""
        series = list(self.scenario.rain.values())
        return {
            "scenario": {
                "key": self.scenario.key,
                "label": self.scenario.label,
                "caption": self.scenario.caption,
                "duration_s": self.scenario.duration_seconds,
                "first_hour": self.scenario.hours[0],
                "start_hour": self.scenario.start_index,
                "rain_mean": [round(sum(v) / len(series), 1) for v in zip(*series, strict=True)],
                "what_if_mm_per_hour": self.what_if_mm_per_hour,
            },
            "time_s": round(self.time_s, 2),
            "clock": self.clock,
            "rain_hour": round(self.rain_hour, 3),
            "rain_mm": round(self.mean_rain(), 1),
            "hospitals": [self.hospital_state(h) for h in self.hospitals.values()],
            "ambulances": [self.ambulance_view(a) for a in self.ambulances.values()],
            "routes": {a.id: self.route(a) for a in self.ambulances.values() if a.path},
            "flood": [self.flood_view(k) for k in self.flood_points],
            "wards": self.ward_lost,
            "events": self.events[-SNAPSHOT_EVENTS:],
            "impact": self.impact(),
        }
