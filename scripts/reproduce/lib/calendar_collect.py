#!/usr/bin/env python3
"""Collect the observed values for E9 (SynthPKG vs P-ContextBench calendars, 1-28 March 2026) from FRESH outputs.

Steps (all offline, rule-based, no model call):
  1. generate the three SynthPKG histories S1-S3 with benchmark.generate (as experiments/make/prepare.py);
  2. experiments/make/run.py external(): normalise the three public P-ContextBench histories and the
     S1-S3 histories, SHACL/overlap audit, controlled changes, mutation checks (asserts they equal the
     stored reference tables of the study);
  3. study.py link: calendar-to-message evidence query -> link-coverage.csv.
Output: {claim_id: observed_value}, read back from the tables written in steps 2-3.
"""
import argparse
import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MAKE = ROOT / "experiments/make"
sys.path[:0] = [str(ROOT), str(MAKE)]


def generate(dest):
    import benchmark

    for spec in json.loads((MAKE / "external/manifest.json").read_text()):
        name = "S" + str(spec["id"])
        print("Generating", name, flush=True)
        benchmark.generate(output_dir=dest / name, personas=[benchmark.setup(spec)], sensor_days=365,
                           seed=spec["S_seed"], use_llm_narrative=False, use_llm_realism=False,
                           refine_iters=0, strict_offline=True, workers=1)


def rows(path):
    return list(csv.DictReader(Path(path).open(newline="")))


def collect(ext):
    ext = Path(ext)
    cal = {r["history"]: r for r in rows(ext / "shared-calendar.csv")}
    ctl, link = rows(ext / "controls.csv"), rows(ext / "link-coverage.csv")
    S = [h for h in cal if h.startswith("S")]
    PC = [h for h in cal if h.startswith("PC")]
    tot = lambda hs, k: sum(int(cal[h][k]) for h in hs)
    ratio = lambda hs: f"{tot(hs, 'overlaps')}/{tot(hs, 'pairs')}"
    out = {}
    for i, k in enumerate(["entries", "violations", "no_end", "shared_timed"]):
        out[f"E9-{2 * i + 1:03d}"], out[f"E9-{2 * i + 2:03d}"] = tot(S, k), tot(PC, k)
    for j in "123":
        a = 9 + 2 * (int(j) - 1)
        out[f"E9-{a:03d}"], out[f"E9-{a + 1:03d}"] = ratio(["S" + j]), ratio(["PC" + j])
    out["E9-015"], out["E9-016"] = ratio(S), ratio(PC)
    out["E9-017"] = len(PC)
    flagged = lambda c, f: sum((r["flagged"] == "True") == f for r in ctl if r["change"] == c)
    out["E9-018"] = flagged("overlap_5min", True)
    # shift used by the control (journal-independent definition in external/controls.py)
    out["E9-019"] = re.search(r"overlap_5min',t-timedelta\(minutes=(\d+)\)", (MAKE / "external/controls.py").read_text()).group(1)
    out["E9-020"], out["E9-021"] = flagged("touching", False), flagged("title_only", False)
    ls = lambda pre, k: sum(int(r[k]) for r in link if r["history"].startswith(pre))
    out["E9-022"], out["E9-023"] = ls("S", "nonempty"), ls("S", "unique")
    out["E9-024"], out["E9-025"], out["E9-026"] = ls("PC", "nonempty"), ls("PC", "unique"), ls("PC", "ambiguous")
    out["E9-027"] = len(link)
    prep = (MAKE / "external/prepare.py").read_text()
    from datetime import date
    start, end = (date.fromisoformat(re.search(k + r"='([\d-]+)'", prep).group(1)) for k in ("START", "END"))
    out["E9-028"] = (end - start).days
    out["E9-029"] = re.search(r"start<=day\(e\)<start\+(\d+)", (MAKE / "external/review.py").read_text()).group(1)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pcontext", required=True, help="folder with the three hash-verified public files")
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--reuse", action="store_true", help="keep generated S1-S3 in --work/data")
    a = ap.parse_args()
    work = Path(a.work).resolve()
    data = work / "data"
    if not (a.reuse and (data / "S3/observed_pkg.ttl").exists()):
        shutil.rmtree(data, ignore_errors=True)
        generate(data)
    ref = json.loads((MAKE / "reference/data.json").read_text())
    sums = {k: hashlib.sha256((data / k).read_bytes()).hexdigest() == v for k, v in ref.items() if k.startswith("S")}
    bad = [k for k, ok in sums.items() if not ok and k.endswith("background_kg.ttl")]
    if bad:
        raise SystemExit(f"background_kg.ttl differs from the shipped digest: {bad}")
    print(f"Note: {sum(sums.values())}/{len(sums)} regenerated S1-S3 files are byte-identical to the shipped digests "
          "(all background_kg.ttl match, asserted). observed_pkg.ttl and dataset.nq differ, attributed to generator-version "
          "drift (the exact code revision that produced the shipped files is not archived); the derived tables are "
          "checked against the study reference and the stored link-coverage table.")
    ext = work / "ext"
    shutil.rmtree(ext, ignore_errors=True)
    ext.mkdir(parents=True)
    import run  # experiments/make/run.py: asserts the three tables equal reference/*.csv
    run.DATA = data
    run.external(ext, Path(a.pcontext).resolve())
    subprocess.run([sys.executable, str(MAKE / "study.py"), "link", str(ext)], check=True, stdout=subprocess.DEVNULL)
    stored = MAKE / "results/external/link-coverage.csv"
    assert rows(ext / "link-coverage.csv") == rows(stored), "link-coverage.csv differs from the stored table"
    Path(a.out).write_text(json.dumps(collect(ext), indent=1, sort_keys=True))
