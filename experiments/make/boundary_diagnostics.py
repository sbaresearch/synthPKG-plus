"""Transparent evidence checks separate from the model's judgments."""

import argparse
from collections import Counter
from datetime import datetime
from pathlib import Path

from boundary_analysis import csvrows
from journal.common import read, table
from message_audit import get_weekday


def report(base, out):
    summary = {}
    examples = []
    for run, root in [("filter", base), ("linked", base / "linked")]:
        d = root / "audit"
        versions = read(d / "singles.json")
        verdicts = csvrows(d / "verdicts.csv")
        pairs = {(r["key"], r["condition"]): r for r in verdicts}
        controls = [r for r in verdicts if r["condition"] == "control"]
        assert (
            len(controls) == 48
            and len({(r["cohort"], r["history"]) for r in controls}) == 48
        )
        evidence = Counter()
        for r in csvrows(d / "index.csv"):
            h = r["cohort"], r["history"]
            a = r["condition"]
            before, after = (versions[r[k]][1] for k in ("pre", "post"))
            assert dict(before, message=after["message"]) == after

            def wrong(x):
                day = get_weekday(x["message"])
                actual = datetime.fromisoformat(x["start"]).strftime("%a").lower()
                return "" if not day else int(day != actual)

            o, n = wrong(before), wrong(after)
            if r["comparison"]:
                v = pairs[r["comparison"], a]
                examples.append(
                    dict(
                        run=run,
                        cohort=h[0],
                        history=h[1],
                        condition=a,
                        id=r["id"],
                        planned_topic=before["planned_topic"],
                        calendar_title=before["title"],
                        place=before["place"],
                        start=before["start"],
                        weekday=before["weekday"],
                        original=before["message"],
                        revision=after["message"],
                        preferred=v["preferred"],
                        conflict_before=v["before"],
                        conflict_after=v["after"],
                        weekday_wrong_before=o,
                        weekday_wrong_after=n,
                    )
                )
            for metric, indicator in [
                ("weekday_fixed", o == 1 and n == 0),
                ("weekday_introduced", o == 0 and n == 1),
                ("weekday_removed", o != "" and n == ""),
                (
                    "ward_project_before",
                    before["title"].lower() == "ward round"
                    and "project review" in before["message"].lower(),
                ),
                (
                    "ward_project_after",
                    after["title"].lower() == "ward round"
                    and "project review" in after["message"].lower(),
                ),
            ]:
                evidence[h, a, metric] += int(indicator)
        for r in csvrows(out / (run + "-coverage.csv")):
            h = r["cohort"], r["history"]
            info = summary.setdefault(
                h,
                dict(
                    cohort=h[0],
                    history=h[1],
                    planner=r["planner"],
                    meetings=r["shared"],
                    original_linked=r["original_linked"],
                ),
            )
            info[run + "_linked"] = r["linked"]
            if run == "linked":
                info["changed_meeting_times"] = len(
                    read(root / h[0] / h[1] / "rescheduling-diff.json")
                )
                info["missing_visits"] = r["current_visit_link_flag"]
        for r in csvrows(out / (run + "-histories.csv")):
            h = r["cohort"], r["history"]
            a = r["condition"]
            if a == "archived" and run == "linked":
                continue
            prefix = "original" if a == "archived" else run + "_" + a
            for k in (
                "edits",
                "revision_preferred",
                "original_preferred",
                "pair_repaired",
                "pair_introduced",
            ):
                summary[h][prefix + "_" + k] = r[k]
            if run == "linked" and a != "archived":
                for metric in (
                    "weekday_fixed",
                    "weekday_introduced",
                    "weekday_removed",
                    "ward_project_before",
                    "ward_project_after",
                ):
                    summary[h][prefix + "_" + metric] = evidence[h, a, metric]
    assert len(summary) == 48
    table(out / "per-history.csv", summary.values())
    table(out / "message-changes.csv", examples)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("base", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    report(args.base, args.out)
