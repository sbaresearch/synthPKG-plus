"""End-to-end sensitivity using the corrected prompt in addition to the admission fix.
Reuse exact matches only. All live calls share the original monetary ceiling."""

import argparse
import shutil
from pathlib import Path

import evidence_ablation
import evidence_audit
import matched_report
import title_sensitivity
import transfer
from boundary_run import COHORTS
from journal.common import read, save
from journal.mini import Budget


def copy_cache(source, target):
    for p in source.glob("**/responses/*/*.json"):
        dest = target / p.relative_to(source)
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, dest)
        else:
            assert read(dest) == read(p)


def run(base, live=False, workers=10):
    confirm = base / "linked"
    confirm.mkdir(parents=True, exist_ok=True)
    budget = Budget(base, max_attempts=4000) if live else None
    for name in COHORTS:
        case = confirm / name
        copy_cache(base / name, case)
        transfer.run(
            case,
            live,
            workers,
            name == "replication",
            notice_policy="linked",
            shared_budget=budget,
        )
        for h in sorted(case.glob("*_01")):
            before = base / name / h.name
            assert read(before / "profile.json") == read(h / "profile.json")
            for x in ["schedule", "initial/records", "revised/records"]:
                if h.name.endswith("_S_01"):
                    assert read(before / (x + ".json")) == read(h / (x + ".json"))

            def meetings(p, k):
                return {
                    r["id"]: r
                    for r in read(p / (k + ".json"))
                    if r["kind"] == "meeting"
                }

            assert meetings(before, "proposals") == meetings(h, "proposals"), h
            x, y = meetings(before, "schedule"), meetings(h, "schedule")
            assert x.keys() == y.keys()
            for i, r in x.items():
                assert dict(r, start=y[i]["start"], end=y[i]["end"]) == y[i]
            save(
                h / "rescheduling-diff.json",
                [
                    dict(id=i, old=x[i]["start"], new=y[i]["start"])
                    for i in x
                    if x[i] != y[i]
                ],
            )
        matched_report.report(case, confirm / (name + "-scores"), verify=True)
    copy_cache(base / "ablation", confirm / "ablation")
    evidence_ablation.run(confirm, live, workers, ledger=base)
    copy_cache(base / "audit" / "pairs", confirm / "audit" / "pairs")
    evidence_audit.run(confirm, live, workers, ledger=base)
    for suite in [base, confirm]:
        title_sensitivity.run(
            suite / "main", suite / "title-rerun", base if live else None, extended=True
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--live", action="store_true")
    p.add_argument("--workers", type=int, default=10)
    a = p.parse_args()
    run(a.out, a.live, a.workers)
