#!/usr/bin/env python3
"""Collect every E11 value from the recomputed travel statistics in a work directory.

The work directory holds the shipped paired extracts (personas.csv, trips.csv per country and arm),
freeze.json and stats/; comparison.csv, diagnostics.json, sensitivity.json, paired-trips.csv and
references.json were recomputed there by conditional_analysis.py (seeded bootstrap and permutation,
10,000 draws) and conditional_sensitivity.py. Generator constants are parsed from the source.
"""
import argparse
import calendar
import csv
import json
import re
import sys
from pathlib import Path


def rows(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def same(d):
    vals = set(d.values())
    return vals.pop() if len(vals) == 1 else json.dumps(d)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--repo", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    w = a.work
    fz = json.loads((w / "freeze.json").read_text())
    dg = json.loads((w / "diagnostics.json").read_text())
    sn = json.loads((w / "sensitivity.json").read_text())
    cmp_ = {(r["country"], r["measure"]): {k: float(x) for k, x in r.items() if k not in ("country", "measure") and x != ""}
            for r in rows(w / "comparison.csv")}
    CC = ("AT", "DE", "FR")
    src = (a.repo / "privpkg/generator/travel.py").read_text()
    lo_hi = re.search(r"min\(([\d.]+), max\(([\d.]+), distance_km\)\)", src)
    root = re.search(r"\(distance / ([\d.]+)\) \*\* ([\d.]+)", src)
    fam = re.search(r"([\d.]+) if purpose == \"family\"", src)
    floor = re.search(r"return max\((\d+), int\(0\.5 \+", src)
    v = {}
    for i, cc in enumerate(CC):
        b = 1 + 5 * i
        for k, (m, col) in enumerate([("night_gap", "reference"), ("night_gap", "before"),
                                      ("night_gap", "after_shuffle"), (None, None), ("night_gap", "after")]):
            v[f"E11-{b + k:03d}"] = (sn[cc]["border_only"]["night_gap"] if m is None else cmp_[cc, m][col])
    pers = {(cc, arm): rows(w / cc / arm / "personas.csv") for cc in CC for arm in ("before", "after")}
    v["E11-016"] = same({cc: len(pers[cc, "after"]) for cc in CC})
    v["E11-017"] = len(dg)
    v["E11-018"] = fz["design"]["per_template"]
    for cc, ids in zip(CC, [(19, 20), (21, 22), (23, 24)]):
        v[f"E11-{ids[0]:03d}"] = sum(int(r["eligible"]) > 0 for r in pers[cc, "after"])
        v[f"E11-{ids[1]:03d}"] = dg[cc]["common_eligible"]
    v["E11-025"] = f"{float(lo_hi.group(2)):g}-{float(lo_hi.group(1)):g}"
    v["E11-026"] = f"{float(root.group(1)):g}"
    v["E11-027"] = fam.group(1)
    v["E11-028"], v["E11-029"] = fz["design"]["official"]["domestic"], fz["design"]["official"]["abroad"]
    for cid, k in (("E11-030", "domestic"), ("E11-031", "abroad")):  # AT reference / unrounded adjusted mean
        c = fz["calibration"][k]
        v[cid] = round(c["reference"] / c["unscaled_mean"], 6)
    v["E11-032"] = floor.group(1)
    v["E11-033"] = fz["design"]["draws"]
    v["E11-034"] = same({cc: dg[cc]["paired_bootstrap_draws"] for cc in CC})
    for cc, ids in (("DE", range(35, 38)), ("FR", range(38, 41))):
        r = cmp_[cc, "night_gap"]
        for cid, col in zip(ids, ("error_reduction", "error_reduction_low", "error_reduction_high")):
            v[f"E11-{cid:03d}"] = r[col]
    for cc, ids in (("DE", range(41, 44)), ("FR", range(44, 47))):
        s = sn[cc]
        for cid, x in zip(ids, (s["extra_error_reduction"], *s["extra_error_reduction_ci"])):
            v[f"E11-{cid:03d}"] = x
    for cc, ids in (("DE", (47,)), ("FR", (48,))):
        t = rows(w / cc / "after" / "trips.csv")
        v[f"E11-{ids[0]:03d}"] = len({r["persona"] for r in t if r["country"] != cc and not r["exclusion"]})
    v["E11-049"] = same({cc: len(sn[cc]["templates_without_configured_destinations"]) for cc in ("DE", "FR")})
    for cc, ids in (("DE", (50, 51, 52)), ("FR", (53, 54, 55))):
        r = cmp_[cc, "short_abroad_pct"]
        for cid, col in zip(ids, ("before", "after", "reference")):
            v[f"E11-{cid:03d}"] = f"{r[col]}%"
    stats_years = {re.search(r"-(\d{4})\.json$", p.name).group(1) for p in (w / "stats").glob("*.json")}
    v["E11-056"] = same({"design": str(fz["design"]["year"]), **{y: y for y in stats_years}}) if len(stats_years) == 1 else "mixed"
    pt = rows(w / "paired-trips.csv")
    firsts = {cc: min(r["start"] for r in pt if r["residence"] == cc and not r["excluded_before"] and not r["excluded_after"])
              for cc in CC}
    v["E11-057"] = same({cc: calendar.month_name[int(d[5:7])] for cc, d in firsts.items()})
    a.out.write_text(json.dumps({k: {"value": x} for k, x in sorted(v.items())}, indent=1))
    print(f"{len(v)} E11 values collected")


if __name__ == "__main__":
    sys.exit(main())
