"""Post hoc visibility diagnostic. Hold the model, prompts, versions and order rule fixed.
Show the changed meeting group once per side, with shared context printed only once.
Never feed these results back to the refiner. No human evaluation is imputed.
"""

import argparse
from pathlib import Path

from behavioural_pilot import (
    HISTORIES,
    INPUTS,
    Calls,
    br,
    freeze,
    judge,
    mini,
    read,
    save,
    table,
)
from journal.behavioural_choices import describe
from journal.planning import validate


def focus(plan, base, after, ids):
    orig = validate(base, plan)
    new = validate(after, plan)
    return dict(
        person=br.profile(plan),
        columns=[
            "start",
            "day",
            "end time",
            "activity",
            "place",
            "counterpart and role where present",
        ],
        shared_context=[
            describe(plan, r)
            for r in sorted(base, key=lambda x: x["start"])
            if r["id"] not in ids and r["kind"] in ("meeting", "trip", "purchase")
        ],
        A=[describe(plan, orig[i]) for i in ids],
        B=[describe(plan, new[i]) for i in ids],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("run", type=Path)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    freeze(args.source, args.run, True)
    out = args.run / "diagnostic"
    out.mkdir(exist_ok=True)
    mini.CAP = 0.50
    budget = mini.Budget(out, max_attempts=30) if args.live else None
    results = []
    for case in HISTORIES:
        plan, _, _, before = [read(args.source / case / k) for k in INPUTS]
        after = read(args.run / case / "after/records.json")
        call = Calls(out / case, budget)
        prior = read(args.run / case / "blind.json")
        for i, group in enumerate(prior["edits"]):
            ids = group["ids"]
            example = focus(plan, before, after, ids)
            if example["A"] == example["B"]:
                raise ValueError("No visible change")
            verdict = judge(call, example, "focus-" + str(i))
            # The two presentations of the identical control would be the same request.
            from behavioural_pilot import JUDGE_PROMPT

            control = call(
                "judge-focus-same-" + str(i),
                JUDGE_PROMPT,
                dict(example, B=example["A"]),
            )
            save(
                out / case / f"pair-{i}.json",
                dict(example=example, verdict=verdict, control=control),
            )
            row = dict(
                history=case,
                events=" ".join(ids),
                field=group["field"],
                primary_full_context=group["outcome"],
                focused=verdict["outcome"],
                first=verdict["responses"][0]["normalised"],
                reverse=verdict["responses"][1]["normalised"],
                identical=control["preference"],
            )
            results.append(row)
            print(row, flush=True)
    table(out / "summary.csv", results)


if __name__ == "__main__":
    main()
