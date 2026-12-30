"""Reproduce the month-boundary and evidence experiments without API access."""

import argparse
import gzip
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "synthpkg"))
os.environ["SYNTHPKG_NO_DOTENV"] = "1"
os.environ["SYNTHPKG_ALLOW_NO_OSM"] = "1"
import boundary_analysis
import boundary_confirmation
import boundary_diagnostics
import boundary_run
import evidence_ablation
import evidence_audit
import platform_audit
import replay_comparison
from journal.common import read, save


def export(base, out, linked=False):
    responses = {}
    for root in (
        ["linked"]
        if linked
        else ["main", "replication", "ablation", "audit", "title-rerun"]
    ):
        for f in (base / root).glob("**/responses/*/*.json"):
            obj = read(f)
            assert obj["key"] == f.stem and set(obj) <= {
                "response",
                "key",
                "model",
                "seconds",
                "usage",
            }
            responses[str(f.relative_to(base))] = obj
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(
        gzip.compress(
            json.dumps(responses, ensure_ascii=False, sort_keys=True).encode(), mtime=0
        )
    )
    print("Stored responses", len(responses))


def restore(base, source):
    for key, obj in json.loads(gzip.decompress(source.read_bytes())).items():
        f = (base / key).resolve()
        if not (
            f.is_relative_to(base.resolve())
            and f.parent.parent.name == "responses"
            and f.suffix == ".json"
            and f.stem == obj["key"]
        ):
            raise ValueError("Invalid archive path")
        if f.exists():
            assert read(f) == obj
        else:
            save(f, obj)


def check(results, old, base, linked=False):
    if not linked:
        restore(base, results / "filter.json.gz")
        boundary_run.run(base, workers=1)
        evidence_ablation.run(base, workers=1)
        evidence_audit.run(base, workers=1)
    else:
        restore(base, results / "linked.json.gz")
        restore(base, results / "filter.json.gz")
        boundary_confirmation.run(base, workers=1)
    boundary_analysis.analyse(base, old, base / "report")
    if linked:
        boundary_diagnostics.report(base, base / "report")
        platform_audit.report(base, base / "report")
    for f in sorted((results / "report").glob("*.csv")):
        if not linked and not f.name.startswith("filter-"):
            continue
        if (base / "report" / f.name).read_bytes() != f.read_bytes():
            raise ValueError("Mismatch " + f.name)
        print("Verified", f.name)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("--results", type=Path, default=HERE / "results" / "boundary")
    a = p.parse_args()
    a.work.mkdir(parents=True, exist_ok=False)
    old, base = a.work / "original", a.work / "revised"
    replay_comparison.run(old)
    check(a.results, old, base)
    check(a.results, old, base, True)
    print("Reproduced both reruns and both ablations offline.")
