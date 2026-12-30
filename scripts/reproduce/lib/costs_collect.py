#!/usr/bin/env python3
"""Collect every E4 value from stored records; no model API is ever called.

Model usage (requests, tokens, USD per stage, sensitivity) is read from the offline replay of
the stored provider responses (experiments/make/results/pkg6x4/assessment/replay.py, which
itself verifies that its tables equal the release). Prices are read from replay.py's RATES.
Hardware, worker and triple-count values come from the stored run records of PKG-100.
Timings (API seconds, wall clock) are reported under "timings" and are never compared.
"""
import argparse
import ast
import csv
import json
import re
import sys
import zipfile
from pathlib import Path


def rows(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def rates(replay_py):
    for n in ast.walk(ast.parse(Path(replay_py).read_text())):
        if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "RATES" for t in n.targets):
            return ast.literal_eval(n.value)
    raise ValueError("RATES not found")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--make", type=Path, required=True)     # experiments/make
    ap.add_argument("--replay", type=Path, required=True)   # replay output dir
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    soc = a.make / "results/pkg-100-social"
    rd = lambda p: json.loads(Path(p).read_text())
    rec, link, val, cov, merge = (rd(soc / f"{n}.json") for n in
                                  ("run-record", "link-run", "validation-run", "coverage-run", "merge-run"))
    usage = rd(a.replay / "summary.json")["model_usage"]
    cost = rows(a.replay / "run-cost.csv")
    controls = rows(a.replay / "controls.csv")
    timing = rows(a.make / "reference/timing.csv")
    prim, sens = usage["primary"], usage["sensitivity_only"]
    ind = sum(int(r["calls"]) for r in cost if r["stage"] == "individual_preference" and r["group"] == "assessment")
    zpath = a.make / "results/pkg6x4/PKG-6x4-reproduction.zip"
    with zipfile.ZipFile(zpath) as z:
        batches = sum(1 for n in z.namelist()
                      if re.search(r"/calls/history_preference/[^/]+/answer\.json$", n))
    rt = rates(a.make / "results/pkg6x4/assessment/replay.py")
    m = re.search(r"sensor_days=(\d+).*?workers=(\d+)", (a.make / "benchmark.py").read_text())
    sizes = merge["named_graph_sizes"]
    v = {
        "E4-002": rec["workers"], "E4-004": link["workers"], "E4-006": val["workers"], "E4-008": cov["workers"],
        "E4-011": rec["os_version"], "E4-012": rec["python"],
        "E4-013": rec["api_calls"] + rec["api_cost_usd"],
        "E4-014": sizes["observed_pkg"], "E4-015": sizes["private_truth"],
        "E4-016": sizes["benchmark_annotations"], "E4-017": sizes["background_kg"],
        "E4-018": prim["calls"], "E4-019": prim["input"], "E4-020": prim["output"], "E4-021": prim["usd"],
        "E4-023": usage["generation"]["calls"], "E4-024": usage["generation"]["usd"],
        "E4-026": usage["refinement"]["calls"], "E4-027": usage["refinement"]["usd"],
        "E4-029": usage["assessment"]["calls"], "E4-030": usage["assessment"]["usd"],
        "E4-032": sens["calls"], "E4-033": prim["calls"] + sens["calls"], "E4-034": prim["usd"] + sens["usd"],
        "E4-035": ind - len(controls), "E4-036": len(controls), "E4-037": ind, "E4-038": batches,
        "E4-046": len(timing), "E4-047": timing[0]["seed"], "E4-048": timing[1]["seed"], "E4-049": timing[2]["seed"],
        "E4-050": sum(c.startswith("repetition_") for c in timing[0]),
        "E4-054": float(timing[0]["median_s"]), "E4-055": float(timing[1]["median_s"]), "E4-056": float(timing[2]["median_s"]),
        "E4-051": sum(c == "warm_up_s" for c in timing[0]),
        "E4-052": m.group(1) if m and m.group(2) == "1" else "unparsed",
        "E4-053": rec["api_calls"] if rec["offline"] and rec["llm_model"] is None else "not offline",
    }
    for i, (model, (lo, hi)) in zip(range(39, 45, 2), [(k, rt[k]) for k in
                                    ("gpt-5.4-mini-2026-03-17", "claude-opus-5-6", "gpt-6.3-astra")]):
        v[f"E4-{i:03d}"], v[f"E4-{i + 1:03d}"] = lo, hi
    out = {k: {"value": x} for k, x in v.items()}
    out["timings"] = {  # reported only, never PASS/FAIL
        "api_minutes_primary": prim["summed_seconds"] / 60,
        "api_minutes_generation": usage["generation"]["summed_seconds"] / 60,
        "api_minutes_refinement": usage["refinement"]["summed_seconds"] / 60,
        "api_minutes_assessment": usage["assessment"]["summed_seconds"] / 60,
        "pkg100_generate_s": rec["wall_s"], "pkg100_link_s": link["wall_s"],
        "pkg100_validate_s": val["wall_s"], "pkg100_cq_s": cov["wall_s"],
        "benchmark_median_s": {r["profile"]: float(r["median_s"]) for r in timing},
    }
    a.out.write_text(json.dumps(out, indent=1))
    print(f"{len(v)} E4 values collected; API time {prim['summed_seconds'] / 60:.1f} min (reported only)")


if __name__ == "__main__":
    sys.exit(main())
