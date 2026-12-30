"""Matched per-history outcomes, with zero-edit histories, controls and influence analysis."""

import argparse
import csv
import random
import re
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from boundary_run import COHORTS
from evidence_audit import ARMS, index
from journal.common import read, table
from matched_report import compare


def csvrows(f):
    with f.open(newline="") as src:
        return list(csv.DictReader(src))


def direction(x):
    return "positive" if x > 0 else "negative" if x < 0 else "even"


def change_rows(old, new):
    x = {i for i in new if i not in old}
    return dict(
        added=len(x),
        removed=len(set(old) - set(new)),
        rewritten=sum(old[k] != new[k] for k in old.keys() & new.keys()),
    )


def coverage(d):
    m = {k for k, r in d.items() if r["kind"] == "meeting" and r.get("contact")}
    n = [r for r in d.values() if r["kind"] == "message"]
    links = {r["about"] for r in n} & m
    counts = Counter(d[k]["start"][:7] for k in m)
    return dict(
        shared=len(m),
        linked=len(links),
        coverage_pct=round(100 * len(links) / len(m), 4),
        messages=len(n),
        cross_month=sum(r["start"][:7] < d[r["about"]]["start"][:7] for r in n),
        over22=sum(max(0, v - 22) for v in counts.values()),
        months_over22=sum(v > 22 for v in counts.values()),
    )


def sweep(root, old, name):
    labels = read(root / "audit" / "labels.json")
    pairs = csvrows(root / "audit" / "verdicts.csv")
    refs = csvrows(root / "audit" / "index.csv")
    reviews = []
    coverage_rows = []
    controls = [v for v in pairs if v["condition"] == "control"]
    assert len(controls) == 48
    for c in COHORTS:
        refv = csvrows(old / (c + "-audit") / "verdicts.csv")
        for h in sorted((root / c).glob("*_01")):
            key = dict(
                cohort=c, profile=h.name[:-5], planner=h.name[-4], history=h.name
            )
            previous = old / c / h.name
            assert read(previous / "profile.json") == read(h / "profile.json")
            initial = index(h / "initial")
            baseline = index(previous / "initial")
            diff = change_rows(baseline, initial)
            if name == "filter":
                assert diff["removed"] == diff["rewritten"] == 0
                for i in initial.keys() - baseline.keys():
                    r = initial[i]
                    m = initial[r["about"]]
                    assert (
                        r["kind"] == "message"
                        and r["start"][:7] < m["start"][:7]
                        and r["contact"] == m["contact"]
                    )
                for k in ["schedule", "proposals"]:
                    x, y = (
                        {r["id"]: r for r in read(t / (k + ".json"))}
                        for t in (previous, h)
                    )
                    assert all(r == y.get(i) for i, r in x.items())
                    assert y.keys() - x.keys() == initial.keys() - baseline.keys()
            oldcov = coverage(baseline)
            newcov = coverage(initial)
            assert oldcov["shared"] == newcov["shared"]
            stats = {k: v for k, v in newcov.items()}
            for source, tag in [(previous, "old"), (h, "current")]:
                score = read(source / "initial/scores.json")
                stats[tag + "_shacl"] = len(score["shacl"])
                for rule in [
                    "visit_link",
                    "overlap",
                    "invitation",
                    "particip" + "ant",
                    "message_time",
                    "message_date",
                ]:
                    for cat in ("flag", "pass", "missing"):
                        stats[tag + "_" + rule + "_" + cat] = score["rules"][rule].get(
                            cat, 0
                        )
                for k in ["meeting_ok", "trip_ok"]:
                    stats[tag + "_" + k] = int(score["evidence"][k])
                formal = read(source / "structural-delta.json")
                for k in ["repaired", "new_conflicts", "lost"]:
                    stats[tag + "_formal_" + k] = len(formal[k])
            coverage_rows.append(
                dict(
                    run=name,
                    **key,
                    **{f"original_{k}": v for k, v in oldcov.items()},
                    **stats,
                    **diff,
                )
            )
            for a in ("archived",) + ARMS:
                archived = a == "archived"
                source = previous if archived else h
                target = (
                    source
                    if archived or a == "standard"
                    else root / "ablation" / c / a / h.name
                )
                before = index(source / "structural")
                after = index(target / "revised")
                assert after.keys() == before.keys()
                changes = {k for k, r in after.items() if r != before[k]}
                v = (
                    [r for r in refv if r["history"] == h.name and int(r["edited"])]
                    if archived
                    else [
                        r
                        for r in pairs
                        if r["condition"] == a
                        and r["cohort"] == c
                        and r["history"] == h.name
                    ]
                )
                assert len(changes) == len(v) and {r["id"] for r in v} == changes
                n = sum(r["kind"] == "message" for r in before.values())
                wins = sum(r["preferred"] == "after" for r in v)
                losses = sum(r["preferred"] == "before" for r in v)
                repairs = sum((r["before"], r["after"]) == ("yes", "no") for r in v)
                introduced = sum((r["before"], r["after"]) == ("no", "yes") for r in v)
                extra = {}
                if not archived:
                    selected = [
                        r
                        for r in refs
                        if r["condition"] == a
                        and r["cohort"] == c
                        and r["history"] == h.name
                    ]
                    assert len(selected) == n
                    for t in ["pre", "post"]:
                        for label in ["yes", "uncertain"]:
                            extra[f"screen_{t}_{label}"] = sum(
                                labels[r[t]] == label for r in selected
                            )
                    extra["screen_repaired"] = sum(
                        (labels[r["pre"]], labels[r["post"]]) == ("yes", "no")
                        for r in selected
                    )
                    extra["screen_introduced"] = sum(
                        (labels[r["pre"]], labels[r["post"]]) == ("no", "yes")
                        for r in selected
                    )
                for stage, idx in [("before", before), ("after", after)]:
                    extra["online_for_physical_" + stage] = sum(
                        r["kind"] == "message"
                        and idx[r["about"]]["place"] != "online"
                        and bool(re.search(r"\bonline\b", r["text"], re.I))
                        for r in idx.values()
                    )
                for prefix in ("new", "old"):
                    extra[prefix + "_record_edits"] = sum(
                        (k not in baseline) == (prefix == "new") for k in changes
                    )
                s0, s1 = (
                    read(source / "structural/scores.json"),
                    read(target / "revised/scores.json"),
                )
                automatic = compare(s0, s1)
                reviews.append(
                    dict(
                        run=name,
                        **key,
                        condition=a,
                        messages=n,
                        edits=len(v),
                        revision_preferred=wins,
                        original_preferred=losses,
                        equal=sum(r["preferred"] == "equal" for r in v),
                        unresolved=sum(
                            r["preferred"] in ("disagree", "uncertain") for r in v
                        ),
                        preference_net=wins - losses,
                        preference_direction=direction(wins - losses),
                        pair_repaired=repairs,
                        pair_introduced=introduced,
                        pair_direction=direction(repairs - introduced),
                        pair_unresolved=sum(
                            any(
                                r[k] in ("disagree", "uncertain")
                                for k in ("before", "after")
                            )
                            for r in v
                        ),
                        **{f"rules_{k}": len(u) for k, u in automatic.items()},
                        lost_evidence=sum(
                            sum(x not in s1["evidence"][k] for x in s0["evidence"][k])
                            for k in ("shared", "advance", "invitation")
                        ),
                        **extra,
                    )
                )
    assert len(reviews) == 240 and len(coverage_rows) == 48
    return coverage_rows, reviews


def aggregate(rows):
    out = {k: sum(r[k] for r in rows) for k in rows[0] if type(rows[0][k]) == int}
    for metric in ("preference", "pair"):
        for direction_ in ("positive", "negative", "even"):
            out[metric + "_" + direction_] = sum(
                r[metric + "_direction"] == direction_ for r in rows
            )
    out.update(
        histories=len(rows),
        with_edits=sum(r["edits"] > 0 for r in rows),
        no_edits=sum(r["edits"] == 0 for r in rows),
        mean_net_preference_per100=round(
            mean(100 * r["preference_net"] / r["messages"] for r in rows), 4
        ),
    )
    return out


def resample(rows, b, d, field):
    # Preserve the pairing of S and P for each persona, stratifying by cohort.
    v = defaultdict(Counter)
    for r in rows:
        a = r["condition"]
        if a == b or a == d:
            net = (
                r["preference_net"]
                if field == "preference"
                else r["pair_repaired"] - r["pair_introduced"]
            )
            v[r["cohort"]][r["profile"]] += (
                (1 if a == d else -1) * 50 * net / r["messages"]
            )
    cells = [list(group.values()) for group in v.values()]
    assert sorted(map(len, cells)) == [6, 18]
    rng = random.Random(310726)
    draws = sorted(
        sum(sum(rng.choices(cell, k=len(cell))) for cell in cells) / 24
        for _ in range(10000)
    )
    return dict(
        outcome=field,
        contrast=d + " minus " + b,
        mean=round(sum(map(sum, cells)) / 24, 4),
        low=round(draws[249], 4),
        high=round(draws[9749], 4),
    )


def analyse(base, old, out):
    out.mkdir(exist_ok=True, parents=True)
    for name, root in [("filter", base), ("linked", base / "linked")]:
        if not (root / "audit/labels.json").exists():
            continue
        cov, rs = sweep(root, old, name)
        table(out / (name + "-coverage.csv"), cov)
        table(
            out / (name + "-histories.csv"),
            rs,
            list(dict.fromkeys(k for r in rs for k in r)),
        )
        groups = []
        for a in ("archived",) + ARMS:
            for c in ("all",) + COHORTS:
                for planner in ("both", "S", "P"):
                    sub = [
                        r
                        for r in rs
                        if (c == "all" or r["cohort"] == c)
                        and (planner == "both" or r["planner"] == planner)
                        and r["condition"] == a
                    ]
                    groups.append(
                        dict(condition=a, cohort=c, planner=planner, **aggregate(sub))
                    )
        table(
            out / (name + "-summary.csv"),
            groups,
            list(dict.fromkeys(k for r in groups for k in r)),
        )
        table(
            out / (name + "-contrasts.csv"),
            [
                resample(rs, b, d, f)
                for b, d in [("A", "B"), ("B", "C"), ("A", "C")]
                for f in ["preference", "repair"]
            ],
        )
        sens = []
        for a in ("standard", "A", "B", "C"):
            sub = [r for r in rs if r["condition"] == a]
            for r in sub:
                x = aggregate([y for y in sub if y != r])
                sens.append(
                    dict(
                        condition=a,
                        omit_cohort=r["cohort"],
                        omit_history=r["history"],
                        **x,
                    )
                )
        table(out / (name + "-omit-one-history.csv"), sens)
        for g in groups:
            if g["cohort"] == "all" and g["planner"] == "both":
                print(
                    name,
                    *[
                        g[k]
                        for k in "condition messages edits with_edits revision_preferred original_preferred preference_positive preference_negative pair_repaired pair_introduced pair_positive pair_negative rules_repaired rules_new rules_lost rules_gained".split()
                    ],
                )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("base", "old", "out"):
        p.add_argument(k, type=Path)
    args = p.parse_args()
    analyse(args.base, args.old, args.out)
