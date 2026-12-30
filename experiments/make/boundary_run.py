"""Paired admission-only sensitivity. Production defaults use the corrected prompt.
Keep the frozen prompts to distinguish the admission rule from changes in planning."""

import argparse
import gzip
import json
from pathlib import Path

import matched_report
import transfer
from journal.common import HERE, read, save
from journal.mini import Budget

REF = HERE / "results" / "matched"
COHORTS = ("main", "replication")


def seed_cache(out):
    frozen = json.loads(gzip.decompress((REF / "responses.json.gz").read_bytes()))
    for key, obj in frozen.items():
        p = Path(key)
        if p.parts[0] not in COHORTS:
            continue
        dest = (out / p).resolve()
        assert (
            dest.is_relative_to(out.resolve())
            and "responses" in p.parts
            and dest.stem == obj["key"]
        )
        if not dest.exists():
            save(dest, obj)
        else:
            assert read(dest) == obj


def run(out, live=False, workers=6):
    out.mkdir(exist_ok=True, parents=True)
    seed_cache(out)
    budget = Budget(out) if live else None
    for name in COHORTS:
        case = out / name
        transfer.run(
            case,
            live,
            workers,
            name == "replication",
            notice_policy="admission_only",
            shared_budget=budget,
        )
        assert (
            read(case / "protocol.json")["roster"]
            == read(REF / name / "protocol.json")["roster"]
        )
        matched_report.report(case, out / (name + "-scores"), verify=True)
        for f in case.glob("*_01/failure.json"):
            if not (f.parent / "complete.json").exists():
                raise RuntimeError(f)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--live", action="store_true")
    p.add_argument("--workers", type=int, default=6)
    a = p.parse_args()
    run(a.out, a.live, a.workers)
