"""Measure which stage changed the records. Never pool counts across different inputs."""

from collections import Counter

from . import (
    behaviour,
    blind,
    experiment,
    fixed_input,
    holdout,
    measure,
    release,
    repair,
    validation4,
    writer_audit,
)
from .common import HERE, read, table


def pilot(previous, current, out):
    ledger = []
    messages = []
    for arm in ["S", "P"]:
        key = f"DE-frequent_traveler_{arm}_01"
        new = current / key
        old = previous / key
        plan = read(old / "profile.json")
        if plan != read(new / "profile.json") or read(old / "schedule.json") != read(
            new / "proposals.json"
        ):
            raise ValueError(f"{arm} proposals or profiles differ")
        original = read(old / "revised/records.json")
        updated = read(new / "revised/records.json")

        def notices(rows):
            return {r["id"]: r for r in rows if r["kind"] == "message"}

        common = set(notices(original)) & set(notices(updated))
        for version, d in [(3, old), (4, new)]:
            schedule = read(d / "schedule.json")
            draft, _ = experiment.project(schedule)
            written = read(
                d / ("writer.json" if version == 4 else "initial/records.json")
            )
            guard, audit = writer_audit.protect(plan, draft, written)
            counts = Counter(r for edit in audit for r in edit["reasons"])
            if version == 4 and (
                guard != read(d / "initial/records.json")
                or audit != read(d / "writer-log.json")
            ):
                raise ValueError("Guard result differs")
            sequence = [
                ("draft", draft),
                ("writer", written),
                ("guard_only_on_old_writer" if version == 3 else "after_guard", guard),
            ]
            sequence.extend(
                (stage, read(d / stage / "records.json"))
                for stage in ["structural", "model", "revised"]
            )
            structural = read(d / "structural/records.json")
            for stage, rows in sequence:
                idx = {r["id"]: r for r in rows}
                score = measure.evaluate(
                    plan, rows, measure.graph(plan, rows), schedule
                )
                rules = score["rules"]
                msgs = notices(rows)
                entry = dict(
                    arm=arm,
                    version=version,
                    stage=stage,
                    records=len(rows),
                    meetings=sum(r["kind"] == "meeting" for r in rows),
                    linked_meetings=len(
                        {r.get("about") for r in msgs.values()} - {None}
                    ),
                    messages=len(msgs),
                    shared_ids=len(common),
                    trips=sum(r["kind"] == "trip" for r in rows),
                    conflicting_trip_pairs=score["descriptives"]["trip_pairs"],
                    shacl=len(score["shacl"]),
                    supported=int(score["evidence"]["meeting_ok"])
                    + int(score["evidence"]["trip_ok"]),
                    changed_since_structural=sum(r != idx[r["id"]] for r in structural)
                    if stage in ("model", "revised")
                    else "",
                    guard_type_reversions=counts["message type"]
                    if "guard" in stage
                    else "",
                    guard_time_additions=counts["supply scheduled time"]
                    if "guard" in stage
                    else "",
                )
                for label in [
                    "message_date",
                    "message_time",
                    "weekly_slot",
                    "booking",
                    "illness",
                    "attendance",
                    "overlap",
                    "visit_link",
                    "participant",
                ]:
                    for state in ["pass", "flag", "missing"]:
                        entry[label + "_" + state] = rules[label].get(state, 0)
                shared = [
                    r for r in rows if r["kind"] != "message" or r["id"] in common
                ]
                check = behaviour.assess(shared, plan, schedule)["rules"]
                for label in ["message_date", "message_time"]:
                    entry["common_" + label + "_pass"] = check[label].get("pass", 0)
                ledger.append(entry)
                for k, r in sorted(msgs.items()):
                    e = idx.get(r.get("about"), {})
                    messages.append(
                        dict(
                            arm=arm,
                            version=version,
                            stage=stage,
                            id=k,
                            retained=k in common,
                            about=e.get("id"),
                            activity=e.get("text"),
                            scheduled=e.get("start"),
                            text=r["text"],
                        )
                    )
    table(out / "stages.csv", ledger)
    table(out / "message-trace.csv", messages)
    return ledger


def cases(source, out):
    data = []
    for part in ["regression", "fresh"]:
        for rep in [1, 2]:
            root = source / part / f"set_{rep:02}"
            plan = read(root / "profile.json")
            labels = read(root / "oracle.json")
            if len(labels) != 12 or sum(l["error"] for l in labels) != 6:
                raise ValueError("Invalid denominators")
            baseline = read(root / f"previous_{rep:02}/structural.json")
            for method in ["previous", "updated"]:
                d = root / f"{method}_{rep:02}"
                stages = [
                    read(d / (s + ".json")) for s in ("structural", "model", "final")
                ]
                if method == "updated":
                    verified, _ = repair.guard_messages(
                        plan, stages[0], stages[1], written_dates=False
                    )
                    if verified != stages[2]:
                        raise ValueError(
                            "Date format patch changed frozen validation records"
                        )
                if stages[0] != baseline:
                    raise ValueError("Model inputs differ")
                for l in labels:
                    ok = [holdout.passes(l, plan, rows) for rows in stages]

                    def message(rows):
                        return " ".join(
                            r["text"]
                            for r in rows
                            if r["kind"] == "message" and r["id"] in l["children"]
                        )

                    data.append(
                        dict(
                            test=part,
                            history=rep,
                            version=3 if method == "previous" else 4,
                            kind=l["category"],
                            event=l["event"],
                            fault=l["error"],
                            passes_rules_only=ok[0],
                            passes_model=ok[1],
                            passes_final=ok[2],
                            added_repair=not ok[0] and ok[2],
                            new_failure=ok[0] and not ok[2],
                            before=message(stages[0]),
                            after=message(stages[2]),
                        )
                    )
    table(out / "llm-attribution.csv", data)


def replay(out):
    base = HERE / "results"
    release.replay(base / "pilot-v3", out / "v3")
    release.replay(base / "pilot-v4", out / "v4")
    pilot(out / "v3", out / "v4", out)
    fixed_input.replay(base / "pilot-v4" / "same-input", out / "v3", out / "same-input")
    validation4.replay(base / "validation-v4", out / "validation")
    cases(out / "validation", out)
    accepted_edits(out / "validation", out)
    for name in [
        "stages.csv",
        "message-trace.csv",
        "llm-attribution.csv",
        "edit-log.csv",
    ]:
        if (base / "pilot-v4" / name).read_bytes() != (out / name).read_bytes():
            raise ValueError(name)
    n = blind.prepare(out / "validation/fresh", out / "v3", out / "v4", out / "review")
    print("PASS protocol 4 stage comparison and", n, "unique blinded items")


def accepted_edits(source, out):
    """Trace intermediate rewrites, including edits that are undone or vetoed later."""
    trace = []
    for part in ["regression", "fresh"]:
        for rep in [1, 2]:
            root = source / part / f"set_{rep:02}"
            labels = read(root / "oracle.json")
            for version, method in [(3, "previous"), (4, "updated")]:
                d = root / f"{method}_{rep:02}"
                index = {r["id"]: r.copy() for r in read(d / "structural.json")}
                published = {r["id"]: r for r in read(d / "final.json")}
                rounds = read(d / "decisions.json")

                def steps():
                    for entry in rounds:
                        if version == 3:
                            for batch in entry["batches"]:
                                for verdict in batch["decisions"]:
                                    if verdict["accepted"]:
                                        yield (
                                            entry["round"],
                                            verdict["id"],
                                            verdict["after"],
                                        )
                        else:
                            for k in entry["accepted"]:
                                text = next(
                                    x["text"] for x in entry["edits"] if x["id"] == k
                                )
                                yield entry["round"] + 1, k, text

                for n, k, text in steps():
                    r = index[k]
                    case = next(
                        (x for x in labels if k in [x["event"], *x["children"]]), None
                    )
                    trace.append(
                        dict(
                            test=part,
                            history=rep,
                            version=version,
                            round=n,
                            id=k,
                            category=case["category"] if case else "context",
                            fault=case["error"] if case else "",
                            activity_site=index.get(r.get("about"), r).get("place"),
                            before=r["text"],
                            after=text,
                            final=published[k]["text"],
                        )
                    )
                    r["text"] = text
                if index != {r["id"]: r for r in read(d / "model.json")}:
                    raise ValueError(f"Unaccounted model change in {d}")
    table(
        out / "edit-log.csv",
        trace,
        [
            "test",
            "history",
            "version",
            "round",
            "id",
            "category",
            "fault",
            "activity_site",
            "before",
            "after",
            "final",
        ],
    )
