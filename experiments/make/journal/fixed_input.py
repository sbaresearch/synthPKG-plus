"""Exploratory ablation. Run only the reviewer on the previous, unguarded pilot."""

import json

from . import behaviour, refinement, repair, semantic
from .common import read, save, table


def run(previous, out, *, offline=False):
    data = []
    trace = []
    for arm in ("S", "P"):
        d = previous / f"DE-frequent_traveler_{arm}_01"
        dest = out / d.name
        plan = read(d / "profile.json")
        raw = read(d / "schedule.json")
        source = read(d / "structural/records.json")
        old = read(d / "revised/records.json")
        call = refinement.LocalCalls(dest, "qwen3:14b", replay_only=offline)
        edited, decisions = semantic.refine(plan, source, call)
        prior, original_veto = repair.guard_messages(plan, source, edited)
        new, guard = repair.guard_messages(plan, source, edited, written_dates=True)
        save(dest / "original-guard.json", original_veto)
        save(dest / "decisions.json", decisions)
        save(dest / "guard-log.json", guard)
        original = {r["id"]: r for r in source}
        for label, rows in [
            ("before", source),
            ("v3_before_veto", read(d / "model/records.json")),
            ("v3", old),
            ("v4_before_veto", edited),
            ("v4_original_guard", prior),
            ("v4", new),
        ]:
            if {r["id"] for r in rows} != set(original):
                raise ValueError("ID mismatch")
            metrics = behaviour.assess(rows, plan, raw)["rules"]
            entry = dict(
                arm=arm, method=label, changed=sum(r != original[r["id"]] for r in rows)
            )
            for k in ["message_date", "message_time", "attendance"]:
                for s in ["pass", "flag", "missing"]:
                    entry[k + "_" + s] = metrics[k].get(s, 0)
            data.append(entry)
            for r in rows:
                if r == original[r["id"]]:
                    continue
                event = original.get(r.get("about"), {})
                trace.append(
                    dict(
                        arm=arm,
                        method=label,
                        id=r["id"],
                        activity=event.get("text"),
                        scheduled=event.get("start"),
                        before=original[r["id"]]["text"],
                        after=r["text"],
                    )
                )
    table(out / "summary.csv", data)
    table(
        out / "changes.csv",
        trace,
        ["arm", "method", "id", "activity", "scheduled", "before", "after"],
    )
    return data


def export(source, target):
    target.mkdir(exist_ok=True, parents=True)
    for name in ("summary.csv", "changes.csv"):
        (target / name).write_bytes((source / name).read_bytes())
    for d in source.glob("*_01"):
        for name in ("decisions.json", "guard-log.json", "original-guard.json"):
            save(target / d.name / name, read(d / name))
        for line in (d / "usage.jsonl").read_text().splitlines():
            item = json.loads(line)
            key = d / "calls" / item["stage"] / (item["key"] + ".json")
            r = read(key)["response"]
            save(
                target / key.relative_to(source),
                dict(
                    response={
                        k: r[k]
                        for k in (
                            "model",
                            "message",
                            "done_reason",
                            "prompt_eval_count",
                            "eval_count",
                        )
                    }
                ),
            )


def replay(source, previous, out):
    for p in source.glob("*/calls/*/*.json"):
        save(out / p.relative_to(source), read(p))
    run(previous, out, offline=True)
    for p in [*source.glob("*.csv"), *source.glob("*/*.json")]:
        if (out / p.relative_to(source)).read_bytes() != p.read_bytes():
            raise ValueError(str(p))
    print("PASS identical-input review")
