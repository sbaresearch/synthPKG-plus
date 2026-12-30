"""Reproducible, paired development comparison. Never combines flags into a realism score."""

import json
from shutil import copyfile

from . import (
    audit,
    blind,
    coordinated,
    holdout,
    measure,
    participants,
    refinement,
    release,
)
from .common import HERE, read, save, table


def pilot(old, new, out):
    results = []
    logs = {}
    for arm in ["S", "P"]:
        name = "DE-frequent_traveler_" + arm + "_01"
        plan = read(old / name / "profile.json")
        if plan != read(new / name / "profile.json"):
            raise ValueError("Planning profiles differ")
        for model, base in [("previous", old), ("updated", new)]:
            root = base / name
            schedule = read(root / "schedule.json")
            states = {
                s: read(root / s / "records.json")
                for s in ["initial", "structural", "model", "revised"]
            }
            original = {r["id"]: r for r in states["initial"]}
            if model == "previous":
                held, log = coordinated.resolve(
                    coordinated.policy(plan, schedule), states["initial"], schedule
                )
                states["new_structure_on_old_input"] = held
                logs[arm] = log
            for stage, rows in states.items():
                res = measure.evaluate(plan, rows, measure.graph(plan, rows), schedule)
                metrics = audit.summarise(rows, plan, schedule)
                dates = {r["id"]: r["start"] for r in rows if r["kind"] == "meeting"}
                meeting = [r for r in rows if r["kind"] == "meeting"]
                shared = {
                    r["id"]
                    for r in schedule
                    if r["kind"] == "meeting"
                    and (r.get("contact") or participants.choices(r, plan) != ["solo"])
                }
                messages = [
                    r
                    for r in rows
                    if r["kind"] == "message" and r.get("about") in dates
                ]
                notices = [r for r in messages if "reminder" not in r["text"].lower()]
                reminders = [r for r in messages if "reminder" in r["text"].lower()]
                pairs = [
                    (r, min(x["start"] for x in notices if x["about"] == r["about"]))
                    for r in reminders
                    if any(x["about"] == r["about"] for x in notices)
                ]
                results.append(
                    dict(
                        arm=arm,
                        method=model,
                        stage=stage,
                        records=len(rows),
                        changed_records=sum(r != original[r["id"]] for r in rows),
                        shacl=len(res["shacl"]),
                        required_questions=int(res["evidence"]["meeting_ok"])
                        + int(res["evidence"]["trip_ok"]),
                        shared=len(shared),
                        shared_identified=sum(
                            bool(r.get("contact")) for r in meeting if r["id"] in shared
                        ),
                        messages=len(messages),
                        events_with_messages=len({r["about"] for r in messages}),
                        personal_notices=sum(
                            r["about"] not in shared for r in messages
                        ),
                        reminders_matched=len(pairs),
                        prior_reminders=sum(r["start"] < first for r, first in pairs),
                        **metrics,
                    )
                )
    table(out / "before-after.csv", results)
    save(out / "fixed-input-repair.json", logs)
    return results


def run_validation(out, seed=None):
    if (out / "design.json").exists():
        seed = read(out / "design.json")["seed"]
    if seed is None:
        import secrets

        seed = secrets.randbelow(10**8)
    holdout.prepare(out, seed)
    holdout.run(out, lambda d: refinement.LocalCalls(d, "qwen3:14b", seed_offset=33600))
    return holdout.score(out)


def export_validation(source, target):
    # Export response contents and token counts only. Gold data stay out of requests.
    target.mkdir(exist_ok=True, parents=True)
    for name in [
        "design.json",
        "summary.csv",
        "paired-cases.csv",
        "method.sha256",
        "inputs.sha256",
    ]:
        if (source / name).is_file():
            copyfile(source / name, target / name)
    usage = []
    for d in sorted(source.glob("set_*")):
        for p in d.glob("*.json"):
            save(target / p.relative_to(source), read(p))
        for f in sorted(d.glob("*/usage.jsonl")):
            root = f.parent
            for p in root.glob("*.json"):
                save(target / p.relative_to(source), read(p))
            seen = set()
            for line in f.read_text().splitlines():
                info = json.loads(line)
                key = info["key"]
                if key in seen:
                    continue
                seen.add(key)
                path = root / "calls" / info["stage"] / (key + ".json")
                r = read(path)["response"]
                if r["done_reason"] != "stop":
                    raise ValueError("Incomplete response")
                save(
                    target / path.relative_to(source),
                    dict(
                        response={
                            k: r[k]
                            for k in [
                                "model",
                                "message",
                                "done_reason",
                                "prompt_eval_count",
                                "eval_count",
                            ]
                        }
                    ),
                )
                usage.append(
                    dict(
                        history=root.name,
                        stage=info["stage"],
                        digest=key,
                        inputs=r["prompt_eval_count"],
                        outputs=r["eval_count"],
                    )
                )
    table(target / "requests.csv", usage)
    save(
        target / "engine.json",
        dict(model="qwen3:14b", seed_offset=33600, provider="local"),
    )


def replay_validation(source, out):
    info = read(source / "design.json")
    holdout.prepare(out, info["seed"])
    for p in sorted(source.glob("set_*/*/calls/*/*.json")):
        save(out / p.relative_to(source), read(p))
    holdout.run(
        out,
        lambda d: refinement.LocalCalls(
            d, "qwen3:14b", replay_only=True, seed_offset=33600
        ),
    )
    holdout.score(out)
    for path in [*source.glob("set_*/*.json"), *source.glob("set_*/*/*.json")]:
        if read(path) != read(out / path.relative_to(source)):
            raise ValueError("Mismatch at " + str(path))
    for name in ["paired-cases.csv", "summary.csv"]:
        if (out / name).read_bytes() != (source / name).read_bytes():
            raise ValueError("Mismatch at " + name)
    print("PASS held-out validation")


def reproduce(out):
    from . import writer_audit

    base = HERE / "results"
    release.replay(base / "pilot-v2", out / "previous")
    release.replay(base / "pilot-v3", out / "updated")
    pilot(out / "previous", out / "updated", out)
    writer_audit.report(out / "previous", out / "updated", out)
    for name in ["before-after.csv", "fixed-input-repair.json"]:
        if (base / "pilot-v3" / name).read_bytes() != (out / name).read_bytes():
            raise ValueError("Mismatch at " + name)
    replay_validation(base / "validation-v3", out / "validation")
    n = blind.prepare(
        out / "validation", out / "previous", out / "updated", out / "review"
    )
    print("PASS before/after comparison and", n, "unique blinded cases")
