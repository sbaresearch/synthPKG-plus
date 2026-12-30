#!/usr/bin/env python3
"""Collect the observed values for E10 (scheduling with / without shared constraints) from a FRESH run.

Inputs written by scheduling.sh:
  --run   output folder of `study.py schedule` (40 histories) and `study.py analyse` (analysis.json)
Output: {claim_id: observed_value}. Study inputs (dates, trips, profile pool) are read back from the
generated profile.json / schedule.json files and from journal/planning.py, never typed here.
"""
import argparse
import csv
import inspect
import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "experiments/make")]

NUM = "zero one two three four five six seven eight nine ten".split()


def collect(run):
    from journal import planning

    run = Path(run)
    ana = json.loads((run / "analysis.json").read_text())
    design = json.loads((run / "design.json").read_text())
    rows = list(csv.DictReader((run / "measurements.csv").open()))
    de, fr = planning.profiles()
    assert sorted(design["profiles"]) == sorted([de, fr]), (design["profiles"], de, fr)
    g = ana["groups"]
    out = {}
    for ids, key in (((1, 2, 3, 7), de), ((4, 5, 6, 8), fr)):
        s, nb = g[f"{key} S initial"], g[f"{key} no_blocks initial"]
        a, b, c, d = (f"E10-{i:03d}" for i in ids)
        out[a] = f"{s.get('histories_with_away_flag', 0)}/{s['graphs']}"
        b_, c_ = f"E10-{ids[1]:03d}", f"E10-{ids[2]:03d}"
        out[b_] = f"{nb.get('histories_with_away_flag', 0)}/{nb['graphs']}"
        out[c_] = nb.get("away_flag", 0)
        out[d] = nb.get("away_flag", 0) + nb.get("away_pass", 0)
    out["E10-009"] = sum(int(r["shacl"]) == 0 for r in rows) if ana["completed"] == len(rows) else 0
    out["E10-010"] = design["runs"]
    out["E10-011"] = len(design["profiles"]) * design["runs"]
    out["E10-012"] = design["months"]
    # per-history study inputs, read back from what was generated
    seeds, reviews, trips, further, sick, purch = [], set(), set(), set(), set(), set()
    for f in sorted(run.glob("*/complete.json")):
        meta = json.loads(f.read_text())
        if meta["seed"] is not None:
            seeds.append(meta["seed"])
        plan = json.loads((f.parent / "profile.json").read_text())
        sched = json.loads((f.parent / "schedule.json").read_text())
        for c in plan["commitments"]:
            t = datetime.fromisoformat(c["start"]), datetime.fromisoformat(c["end"])
            if c["id"] == "review":
                reviews.add(f"{t[0].day} {t[0]:%B} {t[0].year}")
            if c["id"] == "journey":
                trips.add(f"{t[0].day}-{t[1].day} {t[0]:%B}")
        further.add(sum(r["kind"] == "trip" and r["id"] != "journey" for r in sched))
        sick.add(sum(r["kind"] == "health" for r in sched))
        word = re.search(r"roughly (\w+) example purchases per month", plan["targets"]).group(1)
        purch.add(NUM.index(word) if word in NUM else word)
    one = lambda s: next(iter(s)) if len(s) == 1 else "varies:" + "|".join(map(str, sorted(s, key=str)))
    out["E10-013"] = (f"{min(seeds)}-{max(seeds)}" if sorted(set(seeds)) == list(range(min(seeds), max(seeds) + 1))
                  and len(seeds) == 4 * len(set(seeds)) else "gaps")
    out["E10-014"] = inspect.signature(planning.setup).parameters["profile_seed"].default
    out["E10-015"], out["E10-016"] = one(reviews), one(trips)
    out["E10-017"], out["E10-018"], out["E10-019"] = one(further), one(sick), one(purch)
    out["E10-020"] = len(planning.POOL)
    for i, key in enumerate(planning.POOL):  # POOL order: AT x2, DE x2, FR x2; hours then three shares
        hours, *shares = planning.POOL[key]
        for j, v in enumerate([hours] + [round(x * 100) for x in shares]):
            out[f"E10-{21 + 4 * i + j:03d}"] = v
    out["E10-045"] = sum(v.get("away_flag", 0) + v.get("away_pass", 0) for k, v in g.items() if " S initial" in k)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    Path(a.out).write_text(json.dumps(collect(a.run), indent=1, sort_keys=True))
