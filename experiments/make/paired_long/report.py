"""Summarise matched arms and validate the snapshots before packaging."""

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from paired_long.base import HERE, ID, ROOT, read, save
from paired_long.finish import digest


def usage():
    meter = read(ROOT / "provider" / "spending.json")
    roles = {
        json.loads(t)["key"]: json.loads(t)["step"]
        for path in (ROOT / "calls").rglob("requests.jsonl")
        for t in path.read_text().splitlines()
    }
    rows = defaultdict(Counter)
    pending = []
    for entry in meter:
        step = roles[entry["key"]]
        if entry["pending"]:
            pending.append(dict(key=entry["key"], reserve_usd=entry["usd"], stage=step))
            continue
        r = rows[(step, entry["model"])]
        r.update(entry["usage"])
        r.update(calls=1, usd=entry["usd"], sum_api_seconds=entry["seconds"])
    return dict(
        by_stage=[dict(stage=s, model=m, **r) for (s, m), r in sorted(rows.items())],
        calls=sum(r["calls"] for r in rows.values()),
        estimated_usd=sum(r["usd"] for r in rows.values()),
        unsettled_reservations=pending,
    )


def cpu_files(destination):
    report = dict(usage=usage(), arms={})
    variables = [
        "commute_days",
        "office_days_with_onsite_meeting",
        "office_days_without_onsite_meeting",
        "work_in_person",
        "work_virtual",
        "education",
        "pension_median",
        "scholarship_median",
        "work",
        "salary_median",
        "rent_median",
        "housing_costs_median",
    ]
    table = []
    for arm in ["Rule", "LLM"]:
        folder = ROOT / arm / ID
        spec = read(folder / "design.json")
        comparison = read(folder / "day-comparison.json")
        audits = read(folder / "snapshot-audit.json")
        for name, obj in {**spec["variants"], **audits}.items():
            if digest(folder / (name + ".nq")) != obj["sha256"]:
                raise ValueError(f"Stale graph {arm}/{name}")
        for i, pair in enumerate(comparison):
            for status, key in zip(
                ("without", "with"),
                (("unchanged", "first_only"), ("first_only", "history"))[i],
            ):
                x = pair[key]
                table.append(
                    dict(
                        method=arm,
                        transition=pair["transition"],
                        start=pair["start"],
                        end_exclusive=pair["stop_exclusive"],
                        condition=status,
                        scenario=key,
                        **{f: x[f] for f in variables},
                    )
                )
        mail = read(folder / "message-review.json")
        changes = read(folder / "calendar-applied.json")
        v = read(folder / "view.json")
        answers = read(folder / "blind-messages.json")
        report["arms"][arm] = dict(
            scenario={k: spec[k] for k in ("name", "seed", "contexts")},
            scheduled=len(v["events"]),
            work=sum(x["category"] == "work" for x in v["events"]),
            mail=len(mail),
            message_edits={k: x for k, x in mail.items() if x["before"] != x["after"]},
            blind_judgments=answers,
            calendar_changes=changes,
            violations={k: m["shacl"]["violations"] for k, m in audits.items()},
        )
    save(destination / "results.json", report)
    with (destination / "transitions.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=table[0])
        writer.writeheader()
        writer.writerows(table)
    print(report["usage"]["calls"], report["usage"]["estimated_usd"])


def package(dest):
    dest.mkdir(parents=True, exist_ok=True)
    cpu_files(dest)
    path = dest / (ID + "-2024-2026.zip")
    with ZipFile(path, "w", compression=ZIP_DEFLATED, compresslevel=5) as z:
        for name in ("results.json", "transitions.csv"):
            z.write(dest / name, name)
        for name in (
            "plans.json",
            "proposal-rejections.json",
            "environment.json",
            "recurrence.json",
        ):
            z.write(ROOT / name, "inputs/" + name)
        z.write(HERE / "pilot.json", "inputs/pilot.json")
        z.write(HERE / "README.md", "README.md")
        for arm in ["Rule", "LLM"]:
            folder = ROOT / arm / ID
            z.write(folder.parent / "longitudinal.yaml", arm + "/longitudinal.yaml")
            for n in ("before", "after", "history", "unchanged", "first_only"):
                z.write(
                    folder / (n + ".nq"),
                    arm
                    + "/"
                    + ("" if n in ("before", "after") else "native/")
                    + n
                    + ".nq",
                )
            for p in sorted(folder.glob("*.json")):
                z.write(p, arm + "/audit/" + p.name)
    with ZipFile(path) as z:
        assert z.testzip() is None
        for arm in ("Rule", "LLM"):
            snapshots = json.loads(z.read(arm + "/audit/snapshot-audit.json"))
            for v, info in snapshots.items():
                assert (
                    hashlib.sha256(z.read(arm + "/" + v + ".nq")).hexdigest()
                    == info["sha256"]
                )
    print(path, path.stat().st_size)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("destination", type=Path)
    package(ap.parse_args().destination)
