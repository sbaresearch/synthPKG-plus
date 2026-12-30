"""Approximate place coordinates for the PKG-6x4 map: ``python -m viewer.geocode data/PKG-6x4``.

PKG-6x4 places have a name and (mostly) a city, but no coordinates. Each distinct city and venue name is looked up ONCE
with the free Nominatim API (<= 1 request/s, descriptive User-Agent) and the answers are kept in
``viewer/geocode-cache.json`` (committed), so exports are reproducible offline. A venue that is not found, or that lands
farther than ``NEAR_KM`` from its city, is placed near the city centre by ``locate``. Everything on the map is approximate.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

CACHE = Path(__file__).with_name("geocode-cache.json")
AGENT = "synthpkg-plus-viewer (research)"
NEAR_KM = 15.0
SPREAD_KM = 2.0   # a venue without a hit sits within this distance of the city centre (stable per place id)
COUNTRY = {"AT": "Austria", "DE": "Germany", "FR": "France"}


def load() -> dict:
    return json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.is_file() else {}


def key(name: str | None, city: str, cc: str) -> str:
    return f"{name or ''}|{city}|{cc}"


def km(a, b) -> float:
    dy, dx = (a[0] - b[0]) * 111.0, (a[1] - b[1]) * 111.0 * math.cos(math.radians(a[0]))
    return math.hypot(dx, dy)


def locate(cache: dict, place_id: str, name: str | None, city: str, cc: str) -> tuple[float, float] | None:
    """(lat, lon) of a place: its own hit if near the city, else a stable spot near the city centre; None if the city is unknown."""
    centre = cache.get(key(None, city, cc))
    if not centre:
        return None
    hit = cache.get(key(name, city, cc))
    if hit and km(hit, centre) <= NEAR_KM:
        return hit[0], hit[1]
    h = hashlib.sha256(place_id.encode()).digest()
    ang, rad = h[0] / 255 * 2 * math.pi, SPREAD_KM * math.sqrt(h[1] / 255)
    return (centre[0] + rad * math.sin(ang) / 111.0,
            centre[1] + rad * math.cos(ang) / (111.0 * math.cos(math.radians(centre[0]))))


def _query(q: str) -> list[float] | None:
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode({"q": q, "format": "json", "limit": 1})
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=30) as r:
        rows = json.load(r)
    return [round(float(rows[0]["lat"]), 5), round(float(rows[0]["lon"]), 5)] if rows else None


def collect(source: Path) -> set[tuple[str | None, str, str]]:
    """Distinct (venue name | None for the city itself, city, country code) of every person's places."""
    import pyoxigraph as ox
    from viewer.pkg6x4 import VARIANT, open_nq, people_ids
    out: set = set()
    for person in people_ids(source):
        types, props = {}, {}
        with open_nq(source, person, VARIANT["planner"], VARIANT["version"]) as fh:
            for q in ox.parse(input=fh, format=ox.RdfFormat.N_QUADS):
                if q.graph_name.value.endswith("benchmark_annotations") or not isinstance(q.subject, ox.NamedNode):
                    continue
                s, p = q.subject.value, q.predicate.value.rsplit("/", 1)[-1]
                if p.endswith("#type"):
                    types.setdefault(s, set()).add(q.object.value.rsplit("/", 1)[-1])
                elif p in {"name", "addressLocality"}:
                    props.setdefault(s, {})[p] = q.object.value
        cc = next(s for s in types if s.endswith("/" + person)).rsplit("/", 2)[-2][:2]
        for s, t in types.items():
            if "Place" in t and (city := props.get(s, {}).get("addressLocality")):
                out.add((None, city, cc))
                if props[s].get("name") and "home" not in s:
                    out.add((props[s]["name"], city, cc))
    return out


def main(source: Path) -> None:
    cache = load()
    todo = sorted((t for t in collect(source) if key(*t) not in cache), key=lambda t: (t[0] is not None, t))
    print(f"{len(todo)} lookups", file=sys.stderr)
    for name, city, cc in todo:
        q = f"{name}, {city}, {COUNTRY[cc]}" if name else f"{city}, {COUNTRY[cc]}"
        cache[key(name, city, cc)] = _query(q)
        CACHE.write_text(json.dumps(cache, indent=0, ensure_ascii=False, sort_keys=True), encoding="utf-8")
        time.sleep(1.1)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
