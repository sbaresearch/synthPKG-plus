"""Re-critique exactly the histories with empty or punctuation-only meeting titles."""

import argparse
import shutil
from pathlib import Path

from journal import repair, semantic, writer_audit
from journal.common import read, save, table
from journal.mini import Api, Budget


def run(source, out, ledger, *, extended=False):
    budget = Budget(ledger, max_attempts=4000 if extended else 1692) if ledger else None
    summary = []
    for root in sorted(source.glob("*_01")):
        original = read(root / "structural/records.json")
        rows, restored = writer_audit.restore_titles(
            original, read(root / "schedule.json")
        )
        if not restored:
            continue
        case = out / root.name
        plan = read(root / "profile.json")
        if not (case / "responses").exists():
            for d in (root / "responses").glob("semantic-*"):
                shutil.copytree(d, case / "responses" / d.name, dirs_exist_ok=True)
        edited, log = semantic.refine(plan, rows, Api(case, budget))
        final, guard = repair.guard_messages(plan, rows, edited, written_dates=True)
        for k, v in [
            ("revised/records", final),
            ("structural/records", rows),
            ("decisions", log),
            ("guard-log", guard),
            ("restored", restored),
        ]:
            save(case / (k + ".json"), v)

        def changed(before, after):
            idx = {r["id"]: r for r in before}
            return [r for r in after if r != idx[r["id"]]]

        base = changed(original, read(root / "revised/records.json"))
        rerun = changed(rows, final)
        summary.append(
            dict(
                history=root.name,
                restored=len(restored),
                old_edits=len(base),
                old_affected=sum(r.get("about") in restored for r in base),
                new_edits=len(rerun),
                new_affected=sum(r.get("about") in restored for r in rerun),
            )
        )
        print(summary[-1])
    if summary:
        table(out / "sensitivity.csv", summary)
    else:
        save(out / "no_missing_titles.json", [])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("source", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--live-ledger", type=Path)
    a = p.parse_args()
    run(a.source, a.out, a.live_ledger)
