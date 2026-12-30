"""Sample inputs for the configurable dated generator without reading any output."""
from __future__ import annotations

import hashlib
import random
from datetime import date, timedelta
from pathlib import Path
import yaml
from longitudinal_design import _UniqueLoader, day, fields, positive, specification, strings


def stream(seed, *parts):
    key = "|".join(map(str, (seed, *parts)))
    return random.Random(int.from_bytes(hashlib.sha256(key.encode()).digest(), "big"))


def draw_range(rng, limits):
    if (not isinstance(limits, list) or len(limits) != 2 or
            any(type(n) is not int or n < 0 for n in limits) or limits[0] > limits[1]):
        raise ValueError(f"Expected ordered non-negative integer range, got {limits}")
    return rng.randint(*limits)


def month(start, offset):
    year, m = divmod(start.month - 1 + offset, 12)
    return date(start.year + year, m + 1, 1)


def read(path):
    return yaml.load(Path(path).read_text(encoding="utf-8"), Loader=_UniqueLoader)


def applies(rule, person):
    return ("profiles" not in rule or person.archetype in rule["profiles"]) and (
        "min_age" not in rule or person.age >= rule["min_age"])


def move(rule, rng, person, cfg):
    choices = []
    for area in rule["destinations"]:
        if area == "local":
            choices.append((area, person.city))
        else:
            towns = person.locale_config.satellite_towns.get(person.city, {}).get(area, [])
            choices.extend((area, t["name"]) for t in towns)
    choices = [item for item in choices if item[1] != person.home_city]
    if choices:
        area, home = rng.choice(choices)
        return dict(home=home, tenure=rng.choice(cfg["housing"]),
                    minutes=draw_range(rng, cfg["commute_minutes"][area]))


def new_job(person, rng):
    lc = person.locale_config
    pool = [name for name in lc.employer_pools[person.employer_type]
            if name and name != person.employer and
            (name not in lc.employer_cities or person.city in lc.employer_cities[name])]
    if pool:
        return dict(employer=rng.choice(pool), job_title=person.job_title,
                    mode=person.work_mode, tier=person.income_tier)


def sample(path):
    cfg = read(path)
    fields(cfg, ["seed", "observation", "settings_from", "locale", "strata", "housing",
                 "commute_minutes", "changes", "periods", "linking"])
    if type(cfg["seed"]) is not int:
        raise ValueError("Provide an integer master seed")
    if not strings(cfg["housing"], "housing") or not set(cfg["housing"]) <= {"owned", "rental", "shared"}:
        raise ValueError("Invalid housing choices")
    settings = read(Path(path).parent / cfg["settings_from"])["settings"]
    data = dict(observation=cfg["observation"], settings=settings, profiles=[])
    start, end = [day(cfg["observation"][key]) for key in ("start", "end")]
    if start.day != 1 or end <= start:
        raise ValueError("Begin on the first day of a month and specify a later end")
    for group in ("changes", "periods"):
        for rule in cfg[group]:
            if type(rule["probability"]) not in (int, float) or not 0 <= rule["probability"] <= 1:
                raise ValueError("Invalid probability")
            if group == "changes":
                extra = {"move": ["destinations"], "retire": ["tier"], "job_change": []}
                fields(rule, ["kind", "months", "probability", *extra[rule["kind"]]], ["profiles", "min_age"])
            if month(start, rule["months"][1]) > end:
                raise ValueError("Sampling window outside observation")
    notes = []
    for group in cfg["strata"]:
        fields(group, ["profile", "count"], ["age_range", "locale"])
        positive(group["count"], "count")
        for _ in range(group["count"]):
            i = len(data["profiles"]) + 1
            def rng(*parts):
                return stream(cfg["seed"], i, *parts)
            minutes = cfg["commute_minutes"]
            row = dict(profile=group["profile"], locale=group.get("locale", cfg["locale"]),
                       seed=rng("persona").getrandbits(63), housing=rng("housing").choice(cfg["housing"]),
                       commute_minutes=draw_range(rng("commute"), minutes["default"]))
            if "age_range" in group:
                row["age_range"] = group["age_range"]
            data["profiles"].append(row)
            person, _ = specification(i, data)
            row["commute_minutes"] = draw_range(rng("commute"), minutes.get(person.commute_pattern, minutes["default"]))
            changes, periods = [], []
            for section, target in [("changes", changes), ("periods", periods)]:
                for index, rule in enumerate(cfg[section]):
                    kind = rule["kind"]
                    r = rng(section, index)
                    decision = dict(person=person.id, section=section, rule=index, kind=kind)
                    notes.append(decision)
                    if not applies(rule, person):
                        decision["status"] = "ineligible"
                        continue
                    decision["draw"] = r.random()
                    if decision["draw"] >= rule["probability"]:
                        decision["status"] = "not_drawn"
                        continue
                    when = month(start, draw_range(r, rule["months"]))
                    if section == "periods":
                        until = when + timedelta(days=draw_range(r, rule["days"]) - 1)
                        if until > end:
                            raise ValueError("Period extends past observation. Shorten the configured range.")
                        item = {k:v for k,v in rule.items() if k not in
                                {"months","days","probability","min_age","profiles"}}
                        target.append(dict(item, id=f"period{index}", start=when, end=until))
                    else:
                        if any(e["date"] == when for e in changes) or (kind != "move" and
                               any(e["kind"] != "move" for e in changes)):
                            decision["status"] = "conflicting_transition"
                            continue
                        params = None
                        if kind == "move":
                            params = move(rule, r, person, cfg)
                        elif person.employer and kind == "retire":
                            params = dict(tier=rule["tier"])
                        elif person.employer and kind == "job_change":
                            params = new_job(person, r)
                        if not params:
                            decision["status"] = "no_compatible_option"
                            continue
                        target.append(dict(kind=kind, date=when, **params))
                    decision["status"] = "applied"
            row["changes"] = sorted(changes, key=lambda x:x["date"])
            row["periods"] = periods
            specification(i, data)
    if not data["profiles"]:
        raise ValueError("Empty cohort")
    if len({r["seed"] for r in data["profiles"]}) != len(data["profiles"]):
        raise ValueError("Duplicate input seed")
    return data, notes
