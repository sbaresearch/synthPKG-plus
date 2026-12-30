"""Read and validate a scenario. Dates refer to whole days, including the end day."""
from __future__ import annotations

import json
import re
import sysconfig
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESOURCES = HERE.parents[1]
if not (RESOURCES / "queries/competency-v2/cq18.rq").exists():
    RESOURCES = Path(sysconfig.get_path("data")) / "share/synthpkg"
SHAPES = RESOURCES / "ontology/shapes-timeline.ttl"


def query_paths():
    return [RESOURCES / "queries/competency-v2" / f"cq{i}.rq" for i in range(1, 19)]


MONTHLY = {"job": "salary", "retirement": "pension", "residence": "rent",
           "club": "club_fee", "study": "tuition", "treatment": "treatment_fee",
           "ownership": "asset_cost"}
REQUIRED = {
    "job": {"agent", "workplace"}, "study": {"agent"}, "residence": {"asset", "tenure"},
    "ownership": {"asset"}, "care": {"dependent"}, "club": {"agent"},
    "hobby": set(), "treatment": {"agent"}, "retirement": set(),
}
EXTRA = {
    "job": {"vehicle", "participant", "occupation", "workMode"}, "study": {"participant"},
    "care": {"coCarer", "parenthood"}, "ownership": {"purchase", "sale"},
    "club": {"participant", "interest"}, "hobby": {"participant", "interest"},
}


def load_scenario(path=None) -> dict:
    """Load a reusable JSON scenario. The default is the bundled fictional example."""
    with (Path(path) if path else HERE / "demo.json").open(encoding="utf-8") as stream:
        return json.load(stream, parse_float=Decimal)


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _text(x):
    return isinstance(x, str) and bool(x.strip())


def _identifier(x):
    _require(_text(x) and re.fullmatch(r"[a-zA-Z0-9_-]+", x), f"Invalid identifier {x!r}")


def _date(value):
    _require(isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value),
             f"Expected YYYY-MM-DD, got {value!r}")
    return date.fromisoformat(value)


@dataclass(frozen=True)
class Period:
    id: str
    kind: str
    owner: str
    name: str
    start: date
    end: date | None
    data: dict

    @property
    def last(self) -> date:
        return self.end or date.max

    def covers(self, day):
        return self.start <= day <= self.last

    def overlaps(self, other):
        return self.start <= other.last and other.start <= self.last


def read_period(raw, data):
    _require(isinstance(raw, dict), "Each period must be an object")
    key = raw.get("id")
    _identifier(key)
    kind = raw.get("kind")
    _require(_text(kind) and kind in REQUIRED, f"{key}: unknown period kind {kind!r}")
    required = REQUIRED[kind] | {"id", "kind", "owner", "name", "start"}
    allowed = required | {"end"} | EXTRA.get(kind, set())
    if kind in MONTHLY:
        allowed |= {"agent", "monthly"}
    _require(not (required - raw.keys()), f"{key}: missing {sorted(required - raw.keys())}")
    _require(not (raw.keys() - allowed), f"{key}: unexpected {sorted(raw.keys() - allowed)}")
    p = Period(key, kind, raw["owner"], raw["name"], _date(raw["start"]),
               _date(raw["end"]) if "end" in raw else None, raw)
    _require(p.start <= p.last and _text(p.name), f"{key}: invalid dates or name")
    actors = [raw[k] for k in ("owner", "coCarer", "participant", "dependent") if k in raw]
    _require(all(_text(a) and a in data["people"] for a in actors), f"{key}: unknown person")
    _require(len(set(actors)) == len(actors), f"{key}: participants must be distinct")
    for label in ("occupation", "interest"):
        if label in raw:
            _require(_text(raw[label]), f"{key}: invalid {label}")
    if "workMode" in raw:
        _require(raw["workMode"] in ("onsite", "hybrid", "remote"), f"{key}: invalid work mode")
    if "parenthood" in raw:
        _require(isinstance(raw["parenthood"], bool), f"{key}: parenthood must be boolean")
    if "agent" in raw:
        _require(_text(raw["agent"]) and raw["agent"] in data["organisations"],
                 f"{key}: unknown organisation")
    for field in ("asset", "vehicle"):
        if field in raw:
            _require(_text(raw[field]) and raw[field] in data["assets"], f"{key}: unknown {field}")
    if kind == "residence":
        _require(data["assets"][raw["asset"]]["kind"] == "property", f"{key}: home must be property")
        _require(raw["tenure"] in ("owner", "rental"), f"{key}: unknown tenure")
        _require(raw["tenure"] == "rental" or "monthly" not in raw, f"{key}: rent on owned home")
    if kind == "job":
        _require(_text(raw["workplace"]), f"{key}: missing workplace")
        if "vehicle" in raw:
            _require(data["assets"][raw["vehicle"]]["kind"] == "car", f"{key}: vehicle must be a car")
    for field in ("monthly", "purchase", "sale"):
        if field in raw:
            value = raw[field]
            _require(type(value) in (int, float, Decimal) and Decimal(str(value)).is_finite()
                     and value > 0, f"{key}: invalid {field} amount")
            _require("agent" in raw, f"{key}: payments require an agent")
    _require("sale" not in raw or p.end is not None, f"{key}: sale requires an end date")
    return p


def check(data):
    _require(isinstance(data, dict), "Expected a scenario object")
    keys = {"id", "start", "end", "people", "organisations", "assets", "currency", "periods"}
    if "observationPlan" in data:
        keys.add("observationPlan")
    _require(data.keys() == keys, f"Missing or unexpected keys: {sorted(keys ^ data.keys())}")
    _identifier(data["id"])
    start, end = _date(data["start"]), _date(data["end"])
    _require(start <= end, "Observation window ends before it starts")
    _require(_text(data["currency"]) and re.fullmatch(r"[A-Z]{3}", data["currency"]),
             "Use a three-letter currency code")
    for group in ("people", "organisations", "assets"):
        _require(isinstance(data[group], dict), f"{group} must be an object")
        for key, value in data[group].items():
            _identifier(key)
            if group == "assets":
                _require(isinstance(value, dict) and value.get("kind") in ("property", "car")
                         and _text(value.get("name")), f"{key}: invalid asset")
                if value["kind"] == "property":
                    _require(_text(value.get("city")), f"{key}: property requires a city")
            else:
                _require(_text(value), f"{key}: invalid name")
    _require(isinstance(data["periods"], list) and data["periods"], "No periods specified")
    periods = [read_period(raw, data) for raw in data["periods"]]
    _require(len({p.id for p in periods}) == len(periods), "Duplicate period id")
    for p, q in combinations(periods, 2):
        if p.owner != q.owner or not p.overlaps(q):
            continue
        if p.kind == q.kind == "residence":
            raise ValueError(f"{p.id}, {q.id}: overlapping primary residences")
        if p.kind == q.kind == "ownership" and p.data["asset"] == q.data["asset"]:
            raise ValueError(f"{p.id}, {q.id}: duplicate ownership for the same asset")
    for p in periods:
        if p.kind != "residence":
            continue
        titles = [q for q in periods if q.kind == "ownership" and q.owner == p.owner
                  and q.data["asset"] == p.data["asset"] and q.overlaps(p)]
        if p.data["tenure"] == "owner":
            _require(any(q.start <= p.start and p.last <= q.last for q in titles),
                     f"{p.id}: owner occupation requires matching ownership throughout")
        else:
            _require(not titles, f"{p.id}: simultaneous rental and ownership of same home")
    return start, end, periods
