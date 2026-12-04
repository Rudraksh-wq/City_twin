"""Places a report can mention, and fuzzy matching tolerant of spelling and transliteration.

Everything here is code over OpenStreetMap, BBMP, hospital and ward data. No model chooses a
location or a confidence figure.
"""

import json
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from citycare.data.paths import cache_path, in_study_area
from citycare.twin.world import World

KIND_WEIGHT = {"flood_point": 1.0, "junction": 0.95, "landmark": 0.92, "hospital": 0.92,
               "road": 0.85, "ward": 0.65}  # fmt: skip
GENERIC_ENDINGS = ("junction", "circle", "signal", "area", "slum", "layout", "main road")
FUZZY_MINIMUM = 0.86
KANNADA = re.compile(r"[\u0c80-\u0cff]")
# Vowel signs and virama that change when a Kannada noun takes a case ending.
KANNADA_TAIL = "\u0cbe\u0cbf\u0cc0\u0cc1\u0cc2\u0cc6\u0cc7\u0cc8\u0cca\u0ccb\u0ccc\u0ccd"


@dataclass
class Place:
    name: str
    kind: str
    lon: float
    lat: float
    edges: tuple[int, ...]
    aliases: set[str] = field(default_factory=set)


@dataclass(frozen=True)
class Mention:
    place: Place
    text: str  # what the report said
    quality: float  # how closely it matched, 0 to 1
    words: int


def key(text: str) -> str:
    """A spelling-tolerant form of an English name: Sarjapura Road and sarjapur road agree."""
    text = re.sub(r"[^a-z0-9]", "", text.lower().replace("w", "v"))
    text = re.sub(r"(?<=[bcdgjkpt])h", "", text)
    text = re.sub(r"(.)\1+", r"\1", text)
    return text.replace("sarjapura", "sarjapur").replace("belanduru", "belandur")


def clean_kannada(text: str) -> str:
    return unicodedata.normalize("NFC", text).replace("\u200c", "").replace("\u200d", "")


def _stem(name: str) -> str:
    name = clean_kannada(name).strip()
    return name.rstrip(KANNADA_TAIL) if len(name) > 3 else name


def _short_forms(name: str) -> set[str]:
    forms = {name}
    lowered = name.lower()
    for ending in GENERIC_ENDINGS:
        if lowered.endswith(" " + ending):
            forms.add(name[: -len(ending) - 1])
    return forms


class Gazetteer:
    def __init__(self, places: list[Place]) -> None:
        self.places = places
        self._english: dict[str, list[Place]] = defaultdict(list)
        self._kannada: dict[str, list[Place]] = defaultdict(list)
        for place in places:
            for alias in {place.name, *place.aliases}:
                if KANNADA.search(alias):
                    self._kannada[_stem(alias)].append(place)
                    continue
                for form in _short_forms(alias):
                    if len(key(form)) >= 4:
                        self._english[key(form)].append(place)
        self._by_prefix: dict[str, list[str]] = defaultdict(list)
        for name in self._english:
            self._by_prefix[name[:3]].append(name)

    def find(self, text: str) -> list[Mention]:
        """Places named in the text, longest and closest matches first."""
        found: dict[int, Mention] = {}

        def keep(place: Place, said: str, quality: float, words: int) -> None:
            mention = Mention(place, said, quality, words)
            held = found.get(id(place))
            if held is None or (words, quality) > (held.words, held.quality):
                found[id(place)] = mention

        tokens = re.findall(r"[A-Za-z0-9']+", text)
        for size in range(5, 0, -1):
            for start in range(len(tokens) - size + 1):
                said = " ".join(tokens[start : start + size])
                wanted = key(said)
                if len(wanted) < 4:
                    continue
                for name in self._by_prefix.get(wanted[:3], []):
                    if name == wanted:
                        quality = 1.0
                    elif abs(len(name) - len(wanted)) <= 2 and len(wanted) >= 6:
                        quality = SequenceMatcher(None, name, wanted).ratio()
                    else:
                        continue
                    # "4th Block" must never match "7th Block".
                    if quality >= FUZZY_MINIMUM and re.sub(r"\D", "", name) == re.sub(
                        r"\D", "", wanted
                    ):
                        for place in self._english[name]:
                            keep(place, said, quality, size)

        kannada = clean_kannada(text)
        for stem, places in self._kannada.items():
            if len(stem) >= 3 and stem in kannada:
                for place in places:
                    keep(place, stem, 1.0, len(stem.split()))

        # A match inside a longer one ("Layout" within "HSR Layout") adds nothing.
        mentions = sorted(found.values(), key=lambda m: (-m.words, -m.quality, m.place.name))
        kept: list[Mention] = []
        for mention in mentions:
            said = mention.text.lower()
            if not any(said != m.text.lower() and said in m.text.lower() for m in kept):
                kept.append(mention)
        return kept


def build_gazetteer(world: World, flood_points: dict, blocked: dict) -> Gazetteer:
    network = world.network
    places: list[Place] = []

    def near(lon: float, lat: float, radius: float = 90.0) -> tuple[int, ...]:
        edges = network.edges_within(lon, lat, radius)
        return tuple(edges or network.edges_within(lon, lat, radius * 3))

    names = json.loads(cache_path("place_names").read_text(encoding="utf-8"))
    names = [n for n in names if in_study_area(n["lon"], n["lat"])]

    for point_id, point in flood_points.items():
        edges = tuple(blocked.get(point_id) or near(point["lon"], point["lat"]))
        places.append(Place(point["name"], "flood_point", point["lon"], point["lat"], edges))

    roads: dict[str, list[int]] = defaultdict(list)
    for edge, name in enumerate(network.name):
        if name:
            roads[str(name)].append(edge)
    road_kannada: dict[str, set[str]] = defaultdict(set)
    for row in names:
        if row["kind"] == "highway":
            road_kannada[key(row["name"])].add(row["name_kn"])
    for name, edges in roads.items():
        lon, lat = network.coords[edges[len(edges) // 2]][0]
        places.append(
            Place(name, "road", float(lon), float(lat), tuple(edges), road_kannada[key(name)])
        )

    landmarks: dict[str, Place] = {}
    for row in names:
        if row["kind"] == "highway" and row["name"] in roads:
            continue
        kind = "junction" if row["kind"] in ("junction", "highway") else "landmark"
        if row["name"] not in landmarks:
            edges = near(row["lon"], row["lat"])
            if edges:
                landmarks[row["name"]] = Place(row["name"], kind, row["lon"], row["lat"], edges)
        if row["name"] in landmarks:
            landmarks[row["name"]].aliases.add(row["name_kn"])
    places.extend(landmarks.values())

    for hospital_id in world.graph.nodes("hospital"):
        hospital = world.graph.node(hospital_id)
        lon, lat = hospital["lon"], hospital["lat"]
        places.append(Place(hospital["name"], "hospital", lon, lat, near(lon, lat)))

    kannada_by_key: dict[str, set[str]] = defaultdict(set)
    for row in names:
        kannada_by_key[key(row["name"])].add(row["name_kn"])
    for feature in world.wards:
        name = feature["properties"]["ward_name"]
        match = [landmarks[n] for n in landmarks if key(n) == key(name)]
        if match:
            places.append(Place(name, "ward", match[0].lon, match[0].lat, match[0].edges,
                                set(kannada_by_key[key(name)])))  # fmt: skip
    # Flood points inherit the Kannada spelling of a place they are named after.
    for place in places:
        if place.kind == "flood_point":
            for form in _short_forms(place.name):
                place.aliases |= kannada_by_key.get(key(form), set())
    return Gazetteer(places)
