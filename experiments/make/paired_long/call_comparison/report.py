"""Audit comparisons, including agreements, ties, rejected preferences and negative findings."""

import csv
import json
import os
import sys
from collections import Counter
from pathlib import Path
from statistics import mean, median

from paired_long.base import read, save
from paired_long.call_comparison.baseline import minute


def write(file, rows):
    with file.open("w", encoding="utf-8-sig", newline="") as h:
        w = csv.DictWriter(
            h, fieldnames=list(dict.fromkeys(k for r in rows for k in r))
        )
        w.writeheader()
        w.writerows(rows)


def classify(r):
    if r["rule"] == r["llm"]:
        return "same_move" if r["start"] != r["rule"] else "unchanged"
    if r["llm"] == r["start"]:
        return "rule_only"
    if r["rule"] == r["start"]:
        return "llm_only"
    return "different_move"


def metrics(rows):
    counts = Counter(r["decision"] for r in rows)
    wins = Counter(r["verdict"] for r in rows)
    out = dict(
        original_overlaps=len(rows),
        with_alternative=sum(bool(r["choices"]) for r in rows),
        same_time=wins["same"],
        different_time=len(rows) - wins["same"],
    )
    for k in ["unchanged", "same_move", "rule_only", "llm_only", "different_move"]:
        out[k] = counts[k]
    for method in ["rule", "llm"]:
        shifts = [r[method + "_shift"] for r in rows if r[method + "_shift"]]
        out[method + "_moved"] = len(shifts)
        out[method + "_overlaps"] = len(rows) - len(shifts)
        out[method + "_total_shift_min"] = sum(shifts)
        out[method + "_mean_shift_min"] = round(mean(shifts), 2) if shifts else None
        out[method + "_median_shift_min"] = median(shifts) if shifts else None
    for k in ["rule", "llm", "equal", "uncertain", "disagreement"]:
        out["judge_" + k] = wins[k]
    return out


def summary(base, out):
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    histories = []
    controls = []
    validation = []
    usage = []
    for d in sorted(base.glob("long??")):
        judgments = read(d / "judgments.json")
        decisions = {}
        for v in judgments:
            a, b = v["votes"]
            assert (
                a["order"]["A"] == b["order"]["B"]
                and b["order"]["A"] == a["order"]["B"]
            )
            assert v["verdict"] == (
                a["winner"] if a["winner"] == b["winner"] else "disagreement"
            )
            if v["control"]:
                assert v["rule"] == v["llm"]
                controls.append(
                    dict(
                        person=d.name,
                        planner=v["arm"],
                        call=v["call"],
                        time=v["rule"],
                        outcome=v["verdict"],
                        vote1=a["winner"],
                        vote2=b["winner"],
                    )
                )
                continue
            k = (v["arm"], v["call"])
            assert k not in decisions
            decisions[k] = v
        paid = read(d / "provider/spending.json")
        for x in paid:
            assert not x["pending"]
            usage.append(
                dict(
                    person=d.name,
                    model=x["model"],
                    cost_usd=x["usd"],
                    **x["usage"],
                    seconds=x["seconds"],
                    hash=x["key"],
                )
            )
        for arm in ["Rule", "LLM"]:
            case = read(d / arm / "baseline.json")
            s = case["stats"]
            batch = []
            valid = read(d / arm / "validation.json")
            for k, r in valid.items():
                assert not r["failures"] and r["shacl"]["conforms"]
                validation.append(
                    dict(
                        person=d.name,
                        planner=arm,
                        method=k,
                        source_sha256=s["source_sha"],
                        output_sha256=r["sha256"],
                        only_call_time_changes=r["time_edits"],
                        overlaps=r["remaining"],
                        shacl_violations=r["shacl"]["violations"],
                    )
                )
            for e in case["rows"]:
                r = dict(e)
                r["decision"] = classify(r)
                r["rule_shift"] = abs(minute(r["rule"]) - minute(r["start"]))
                r["llm_shift"] = abs(minute(r["llm"]) - minute(r["start"]))
                r["verdict"] = "same"
                if r["rule"] != r["llm"]:
                    v = decisions.pop((arm, r["call"]))
                    assert (v["rule"], v["llm"]) == (r["rule"], r["llm"])
                    r["verdict"] = v["verdict"]
                    for i, vote in enumerate(v["votes"]):
                        r["order" + str(i + 1)] = vote["order"]["A"] + " first"
                        r["vote" + str(i + 1)] = vote["winner"]
                        r["reason" + str(i + 1)] = vote["reason"]
                batch.append(r)
            m = metrics(batch)
            for k in ["llm", "rule"]:
                assert (
                    m[k + "_overlaps"] == s[k + "_remaining"] == valid[k]["remaining"]
                )
            histories.append(
                dict(
                    person=d.name,
                    profile=s["profile"],
                    country=s["country"],
                    seed=s["seed"],
                    planner=arm,
                    all_calls=s["calls"],
                    **m,
                )
            )
            rows.extend(batch)
        assert not decisions
    assert len(histories) == 12 and len(controls) == 24 and len(rows) == 611
    results = metrics(rows)
    results.update(
        calls=sum(h["all_calls"] for h in histories),
        controls=Counter(r["outcome"] for r in controls),
        assessment_calls=len(usage),
        assessment_usd=round(sum(x["cost_usd"] for x in usage), 6),
    )
    groups = []
    for label in ("decision", "category", "person", "planner"):
        for value in sorted({r[label] for r in rows}):
            groups.append(
                dict(
                    group=label,
                    value=value,
                    **metrics([r for r in rows if r[label] == value]),
                )
            )
    groups.append(dict(group="all", value="all", **metrics(rows)))
    for k in ("rule_only", "different_move"):
        groups.append(
            dict(
                group="by_distance",
                value=k + "_excluding_equal_distance",
                **metrics(
                    [r for r in rows if r["decision"] == k and not r["same_distance"]]
                ),
            )
        )
    voters = Counter()
    for r in rows:
        if r["verdict"] != "same":
            voters.update([r["vote1"], r["vote2"]])
        r["calendar"] = json.dumps(r["calendar"], ensure_ascii=False)
        r["choices"] = " ".join(r["choices"])
    results["individual_votes"] = voters
    for filename, data in [
        ("histories", histories),
        ("calls", rows),
        ("groups", groups),
        ("controls", controls),
        ("usage", usage),
        ("validation", validation),
    ]:
        write(out / (filename + ".csv"), data)
    save(out / "totals.json", results)
    print(results)


if __name__ == "__main__":
    summary(Path(os.environ["LONG_BATCH_DIR"]), Path(sys.argv[1]))
