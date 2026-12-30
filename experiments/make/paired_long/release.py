"""Build the paired case files, method comparison and reproduction records."""

import argparse
import csv
import hashlib
import os
import subprocess
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from paired_long.base import HERE, read
from paired_long.batch import BASE, ROOT
from paired_long.finish import digest
from paired_long.measure import cadence


def csvfile(path, rows):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def package(path, files):
    hashes = {}
    with ZipFile(path, "w", compression=ZIP_DEFLATED, compresslevel=5) as z:
        for n, p in sorted(files.items()):
            assert ".." not in Path(n).parts and not n.startswith("/")
            z.write(p, n)
            hashes[n] = digest(p)
        z.writestr("SHA256SUMS.txt", "".join(f"{v}  {k}\n" for k, v in hashes.items()))
    with ZipFile(path) as z:
        assert len(z.namelist()) == 1 + len(hashes)
        for key, h in hashes.items():
            assert hashlib.sha256(z.read(key)).hexdigest() == h


def checks(root, arm):
    key = root.name
    f = root / arm / key
    env = read(root / "environment.json")
    spec = read(f / "design.json")
    assert (
        env["seed"] == spec["seed"]
        and spec["start"] == "2024-01-01"
        and spec["end"] == "2026-12-31"
    )
    assert env["config_hash"] == digest(HERE.parent / "config/longitudinal.yaml")
    results = read(f / "snapshot-audit.json")
    assert set(results) == {"before", "after"}
    assert read(f / "validation.json")["conforms"]
    records = read(f / "audit.json")
    for scenario in ("unchanged", "first_only", "history"):
        assert not records[scenario]["failures"]
        if scenario != "unchanged":
            r = records[scenario]["earlier_comparison"]
            assert r["earlier"] > 0 and not (r["lost"] or r["modified"] or r["added"])
            assert all(
                not (q["removed"] or q["added"]) and q["control"]
                for q in records[scenario]["unaffected_finances"].values()
            )
    for name, row in results.items():
        assert (
            row["shacl"]["conforms"] and not row["failures"] and len(row["graphs"]) == 4
        )
        assert all(
            row["months"][k] == 36
            for k in ("calendar", "visits", "threads", "transactions")
        )
        assert row["sha256"] == digest(f / (name + ".nq"))
        events = read(f / ("events-" + name + ".json"))
        stats = row["behavioural"]
        assert not stats["school_staff"], (key, arm, stats["school_staff"][:2])
        assert stats["recurrence"] == cadence(events, env)
        assert not stats["recurrence"]["excess"], (
            key,
            arm,
            stats["recurrence"]["excess_cases"][:3],
        )
        if name == "after":
            assert not (
                {tuple(x) for x in stats["overlaps"]}
                - {tuple(x) for x in results["before"]["behavioural"]["overlaps"]}
            )
    events = read(f / "events-before.json")
    after = read(f / "events-after.json")
    letters = read(f / "message-review.json")
    edited = {k: r for k, r in letters.items() if r["before"] != r["after"]}
    letter_judge = read(f / "blind-messages.json")
    assert set(letter_judge) == set(edited)
    assert all(
        len(j) == 2 and len({t["original_position"] for t in j}) == 2
        for j in letter_judge.values()
    )
    different = read(f / "changes.json")
    assert sum(x != y for x, y in zip(events, after, strict=True)) == len(different)
    assert (results["before"]["sha256"] == results["after"]["sha256"]) == (
        not different and not edited
    )
    applied = read(f / "calendar-applied.json")
    judgement = read(f / "blind-calendar.json")
    if different:
        assert (
            len(judgement["judgments"]) == 2
            and len({j["original_position"] for j in judgement["judgments"]}) == 2
        )
    else:
        assert judgement["status"] == "unchanged"
    stats = results["after"]["behavioural"]
    obs = next(
        v for k, v in results["after"]["graphs"].items() if k.endswith("observed_pkg")
    )
    review = read(f / "calendar-review.json")["longitudinal"]
    row = dict(
        person=key,
        country=spec["country"],
        template=spec["contexts"][0]["template"],
        method=arm,
        observed_triples=obs,
        scheduled_activities=len(events),
        work_meetings=sum(x["category"] == "work" for x in events),
        recurring_work_or_study=sum(stats["recurrence"]["occurrences"].values()),
        excess_recurrences=stats["recurrence"]["excess"],
        overlapping_meetings=len(stats["overlaps"]),
        school_staff_at_work=len(stats["school_staff"]),
        followups=len(letters),
        edited_messages=len(edited),
        factual_repairs=sum(
            all(r["factual_repair"] for r in t) for t in letter_judge.values()
        ),
        preferred_messages=sum(
            all(r["preferred"] == "after" for r in t) for t in letter_judge.values()
        ),
        flagged_groups=len(review["concerns"]),
        groups_edited=sum(t["applied"] for t in applied),
        activities_edited=len(different),
        calendar_preference=judgement["status"],
        shacl_before=results["before"]["shacl"]["violations"],
        shacl_after=results["after"]["shacl"]["violations"],
    )
    return row


def collect(root, dest):
    key = root.name
    summary_dir = root / "results"
    summary_dir.mkdir(exist_ok=True)
    env = dict(os.environ, LONG_CASE=str(int(key[-2:])), LONG_PILOT_OUTPUT=str(root))
    subprocess.run(
        [
            sys.executable,
            "-c",
            'from paired_long.report import cpu_files,ROOT;cpu_files(ROOT/"results")',
        ],
        check=True,
        cwd=BASE,
        env=env,
    )
    a = read(root / "Rule" / key / "design.json")
    b = read(root / "LLM" / key / "design.json")
    assert {k: v for k, v in a.items() if k != "variants"} == {
        k: v for k, v in b.items() if k != "variants"
    }
    rows = [checks(root, t) for t in ("Rule", "LLM")]
    with (summary_dir / "transitions.csv").open() as f:
        transition = [
            dict(
                person=key,
                country=a["country"],
                template=a["contexts"][0]["template"],
                **t,
            )
            for t in csv.DictReader(f)
        ]
    assert len(transition) == 8
    costs = read(summary_dir / "results.json")["usage"]
    assert not costs["unsettled_reservations"], costs["unsettled_reservations"]
    return rows, transition, [dict(person=key, **t) for t in costs["by_stage"]]


def exports(dest, ids):
    dest.mkdir(exist_ok=True, parents=True)
    metrics = []
    tables = []
    charges = []
    for key in ids:
        rows, transition, usage = collect(ROOT / key, dest)
        metrics += rows
        tables += transition
        charges += usage
        print(
            key,
            [
                (r["method"], r["activities_edited"], r["calendar_preference"])
                for r in rows
            ],
            flush=True,
        )
    for r in charges:
        for k in ("cache_read_input_tokens", "cache_creation_input_tokens"):
            r.setdefault(k, 0)
    csvfile(dest / "outcomes.csv", metrics)
    csvfile(dest / "transitions.csv", tables)
    csvfile(dest / "costs.csv", charges)
    cost = sum(t["usd"] for t in charges)
    assert cost <= 12
    print("estimated cost", cost, "calls", sum(t["calls"] for t in charges))
    return metrics, tables, charges


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("destination", type=Path)
    ap.add_argument("--cases", nargs="+", type=int, default=list(range(1, 7)))
    args = ap.parse_args()
    exports(args.destination, [f"long{i:02}" for i in args.cases])
