"""Rescore frozen challenge inputs with the same model and guard as transfer.py."""

import argparse
from pathlib import Path

from journal import coordinated, holdout, repair, semantic
from journal.common import HERE, read, save, table
from journal.mini import Api, Budget


def run(out, ledger):
    budget = Budget(ledger) if ledger else None
    rows = []
    for i in [1, 2]:
        source = HERE / "results" / "validation-v4" / "fresh" / f"set_{i:02}"
        case = out / source.name
        profile, raw, oracle = (
            read(source / (name + ".json")) for name in ("profile", "input", "oracle")
        )
        structural, log = coordinated.resolve(profile, raw)
        model, dec = semantic.refine(profile, structural, Api(case, budget))
        final, guard = repair.guard_messages(
            profile, structural, model, written_dates=True
        )
        for k, v in [
            ("structural", structural),
            ("model", model),
            ("revised", final),
            ("decisions", dec),
            ("guard-log", guard),
            ("formal-log", log),
        ]:
            save(case / (k + ".json"), v)
        for label in oracle:
            states = {
                s: int(holdout.passes(label, profile, b))
                for s, b in [
                    ("initial", raw),
                    ("structural", structural),
                    ("model", model),
                    ("revised", final),
                ]
            }
            if states["initial"] == label["error"]:
                raise ValueError("Frozen error mismatch")
            rows.append(
                dict(
                    case=i,
                    event=label["event"],
                    category=label["category"],
                    injected=int(label["error"]),
                    **states,
                )
            )
    table(out / "challenges.csv", rows)
    for r in rows:
        print(*r.values())


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--live-ledger", type=Path)
    a = p.parse_args()
    run(a.out, a.live_ledger)
