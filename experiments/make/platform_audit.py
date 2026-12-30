"""Post hoc check for meeting platform retention against the pre-writer schedule."""

import argparse
import re
from collections import Counter
from pathlib import Path

from boundary_analysis import csvrows
from journal.common import read, table


def platforms(text):
    return {
        "teams" if x.endswith("teams") else x
        for x in re.findall(
            r"\b(?:zoom|(?:ms |microsoft )?teams|google meet|webex)\b", text.lower()
        )
    }


def state(target, text):
    mentions = platforms(text)
    return "correct" if mentions == target else "different" if mentions else "missing"


def report(base, out):
    all_histories = []
    for run, root in [("filter", base), ("linked", base / "linked")]:
        d = root / "audit"
        versions = read(d / "singles.json")
        groups = {}
        for r in csvrows(d / "index.csv"):
            key = (r["cohort"], r["history"], r["condition"])
            n = groups.setdefault(key, Counter())
            x, y = [versions[r[f]][1] for f in ("pre", "post")]
            target = platforms(x["planned_topic"])
            if x["place"] != "online" or len(target) != 1:
                continue
            u, v = [state(target, z["message"]) for z in [x, y]]
            n["eligible"] += 1
            n["original_" + u] += 1
            n["revised_" + v] += 1
            if u != v:
                n[u + "_to_" + v] += 1
        for (c, h, a), n in groups.items():
            all_histories.append(
                dict(
                    run=run,
                    cohort=c,
                    history=h,
                    condition=a,
                    eligible=n["eligible"],
                    **{
                        f + "_" + q: n[f + "_" + q]
                        for f in ("original", "revised")
                        for q in ("correct", "different", "missing")
                    },
                    removed=n["correct_to_missing"],
                    replaced_incorrectly=n["correct_to_different"],
                    corrected=n["different_to_correct"],
                    added_correctly=n["missing_to_correct"],
                )
            )
    table(out / "platform-cues.csv", all_histories)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("base", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    report(a.base, a.out)
