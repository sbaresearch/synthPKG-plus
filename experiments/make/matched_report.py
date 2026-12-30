"""Descriptive analysis of the naturally occurring histories in the matched comparison.

The post-rule, pre-critique records are the baseline for the incremental LLM effect.
Every case and stage is kept separate. Missing evidence is never a successful repair.
"""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from journal import behaviour, measure, planning
from journal.common import read, save, table

STAGES = ["initial", "structural", "model", "revised"]
TRANSITIONS = [
    ("formal", "initial", "structural"),
    ("critic_before_veto", "structural", "model"),
    ("critic_final", "structural", "revised"),
    ("end_to_end", "initial", "revised"),
]
EDIT_FIELDS = "history profile arm replicate id event counterpart title place start sent before after repaired new lost gained".split()
FLAG_FIELDS = "history profile arm replicate id event kind activity text reason".split()


def context(plan, idx, r):
    e = idx.get(r.get("about"), {})
    return dict(
        event=e.get("id"),
        counterpart=plan["contacts"].get(e.get("contact"), [""])[0],
        title=e.get("text"),
        place=e.get("place"),
        start=e.get("start"),
        sent=r["start"],
    )


def compare(left, right):
    a, b = left["ledger"], right["ledger"]
    diff = measure.delta(left, right)
    gained = sorted(
        k for k in b if b[k] in ("pass", "flag") and a.get(k) not in ("pass", "flag")
    )
    return dict(
        repaired=diff["repaired"],
        new=diff["new_conflicts"],
        lost=diff["lost"],
        gained=gained,
    )


def process(root, validate=False):
    meta = read(root / "complete.json")
    plan = read(root / "profile.json")
    raw = read(root / "schedule.json")
    ident = dict(
        history=root.name,
        profile=meta["profile"],
        arm=meta["arm"],
        replicate=meta["replicate"],
    )
    stages = {}
    data = {}
    scores = []
    for stage in STAGES:
        rec = read(root / stage / "records.json")
        idx = planning.validate(rec, plan)
        data[stage] = idx
        s = read(root / stage / "scores.json")
        if validate:
            computed = measure.evaluate(plan, rec, measure.graph(plan, rec), raw)
            if json.loads(json.dumps(computed)) != s:
                raise ValueError("Score mismatch " + root.name + " " + stage)
        stages[stage] = s
        e = s["evidence"]
        messages = [r for r in rec if r["kind"] == "message"]
        events = [r for r in rec if r["kind"] == "meeting"]
        shared = {r["id"] for r in events if r.get("contact")}
        counts = Counter(r["kind"] for r in rec)
        scores.append(
            dict(
                **ident,
                stage=stage,
                records=len(rec),
                triples=s["triples"],
                meetings=len(events),
                messages=len(messages),
                visits=counts["visit"],
                purchases=counts["purchase"],
                trips=counts["trip"],
                bookings=counts["booking"],
                identified_meetings=len(shared),
                identified_with_notice=len(shared & {m.get("about") for m in messages}),
                months_with_calendar=len({r["start"][:7] for r in events}),
                months_with_records=len({r["start"][:7] for r in rec}),
                shacl=len(s["shacl"]),
                meeting_answer=int(e["meeting_ok"]),
                trip_answer=int(e["trip_ok"]),
                **{
                    f"{k}_{state}": v.get(state, 0)
                    for k, v in s["rules"].items()
                    for state in ("pass", "flag", "missing")
                },
            )
        )
    for stage in STAGES[1:]:
        if set(data[stage]) != set(data["initial"]):
            raise ValueError("Record loss " + root.name)
    before = data["structural"]
    after = data["revised"]
    diffs = compare(stages["structural"], stages["revised"])
    edits = []
    for k, r in before.items():
        if after[k] == r:
            continue
        if r["kind"] != "message" or dict(r, text=after[k]["text"]) != after[k]:
            raise ValueError(f"{root.name} unexpected edit {k}")
        edits.append(
            dict(
                **ident,
                id=k,
                **context(plan, before, r),
                before=r["text"],
                after=after[k]["text"],
                **{
                    label: ",".join(
                        x.split("|")[0] for x in keys if k in x.split("|")[1:]
                    )
                    for label, keys in diffs.items()
                },
            )
        )
    decisions = read(root / "decisions.json")
    reviewed = {k for batch in decisions for k in batch["reviewed"]}
    eligible = {
        k
        for k, r in before.items()
        if r.get("about")
        and r["kind"] in ("message", "purchase", "booking")
        and k not in {e["id"] for e in plan["commitments"]}
    }
    if eligible != reviewed:
        raise ValueError("Review coverage mismatch " + root.name)
    flags = {}
    for batch in decisions:
        for x in batch["flags"]:
            k = x["id"]
            r = before[k]
            flags.setdefault(
                k,
                dict(
                    **ident,
                    id=k,
                    event=x["activity"],
                    kind=r["kind"],
                    activity=before[x["activity"]]["text"],
                    text=r["text"],
                    reason=x["reason"],
                ),
            )
    veto = read(root / "guard-log.json")
    formal = read(root / "formal-log.json")
    reviews = dict(
        **ident,
        eligible=len(eligible),
        reviewed=len(reviewed),
        notices_reviewed=sum(before[k]["kind"] == "message" for k in reviewed),
        issues=sum(len(b["issues"]) for b in decisions),
        round_edits=sum(len(b["accepted"]) for b in decisions),
        proposed_records=len({x["id"] for b in decisions for x in b.get("edits", [])}),
        vetoed=sum(not x["published"] for x in veto),
        retained=len(edits),
        retained_events=len({x["event"] for x in edits}),
        flags_only=len(flags),
        formal_changes=sum(int(x["accepted"]) for x in formal),
        writer_interventions=len(read(root / "writer-log.json")),
        writer_supplied_time=sum(
            "supply scheduled time" in e["reasons"]
            for e in read(root / "writer-log.json")
        ),
        excluded_proposals=sum(
            len(read(f)) for f in (root / "exclusions").glob("*.json")
        ),
        draft_exclusions=sum(
            len(e.get("excluded", [])) for e in read(root / "schedule-log.json")
        ),
    )
    deltas = []
    for label, a, b in TRANSITIONS:
        diff = compare(stages[a], stages[b])
        lost = sum(
            len(v)
            for v in measure.delta(stages[a], stages[b])["lost_evidence"].values()
        )
        changed = sum(r != data[b][k] for k, r in data[a].items())
        s = dict(
            **ident,
            transition=label,
            records_changed=changed,
            evidence_tuples_lost=lost,
            **{k: len(v) for k, v in diff.items()},
        )
        for rule in behaviour.RULES:
            for name, keys in diff.items():
                s[rule + "_" + name] = sum(k.split("|")[0] == rule for k in keys)
        deltas.append(s)
    calls = defaultdict(Counter)
    seen = set()
    for line in (root / "usage.jsonl").read_text().splitlines():
        c = json.loads(line)
        # A later round can submit the very same content as a previous round.
        # Only replayed requests within the same stage share a response.
        fingerprint = (c["stage"], c["key"])
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        phase = (
            "review"
            if c["stage"].startswith("semantic-")
            else "writer"
            if c["stage"].startswith("writer-")
            else "planning"
        )
        calls[phase].update(
            calls=1,
            input_tokens=c["usage"]["input_tokens"],
            output_tokens=c["usage"]["output_tokens"],
        )
        if (root / "responses" / c["stage"] / (c["key"] + ".json")).exists():
            calls[phase]["model_s"] += c["seconds"]
            calls[phase]["cached_tokens"] += (
                c["usage"].get("input_tokens_details", {}).get("cached_tokens", 0)
            )
        if (root / "calls" / c["stage"] / (c["key"] + ".json")).exists():
            response = read(root / "calls" / c["stage"] / (c["key"] + ".json"))[
                "response"
            ]
            if response["done_reason"] != "stop":
                raise ValueError("incomplete response")
            calls[phase]["model_s"] += response.get("total_duration", 0) / 1e9
    costs = [dict(**ident, phase=k, **v) for k, v in calls.items()]
    return scores, deltas, reviews, edits, list(flags.values()), costs


def grouped(rows, keys):
    groups = defaultdict(list)
    for r in rows:
        groups[tuple(r[k] for k in keys)].append(r)
    result = []
    for group, items in sorted(groups.items()):
        row = dict(zip(keys, group))
        row["histories"] = len(items)
        for k, v in items[0].items():
            if k in (
                "history",
                "replicate",
                "profile",
                "arm",
                "transition",
                "stage",
                "phase",
            ):
                continue
            if type(v) not in (int, float):
                continue
            vals = [r[k] for r in items]
            row[k] = sum(vals)
            if k in (
                "records_changed",
                "retained",
                "new",
                "repaired",
                "evidence_tuples_lost",
                "flags_only",
                "shacl",
            ):
                row["histories_with_" + k] = sum(x > 0 for x in vals)
            if k in (
                "records",
                "triples",
                "meetings",
                "messages",
                "months_with_calendar",
                "months_with_records",
                "model_s",
            ):
                row["median_" + k] = median(vals)
                row["min_" + k] = min(vals)
        result.append(row)
    return result


def report(source, out, *, partial=False, verify=False):
    protocol = read(source / "protocol.json")
    cases = protocol["cases"]
    groups = {row["profile"]: row["group"] for row in protocol.get("roster", [])}
    months = read(source / "design.json")["months"]
    from calendar import monthrange

    end = f"2026-{months:02d}-{monthrange(2026, months)[1]}"
    roots = [source / k for k in cases if (source / k / "complete.json").exists()]
    if not roots or (not partial and len(roots) != len(cases)):
        raise ValueError(f"Only {len(roots)}/{len(cases)} complete")
    expected = (
        2
        * len(read(source / "design.json")["profiles"])
        * read(source / "design.json")["runs"]
    )
    if len(cases) != expected or len(set(cases)) != expected:
        raise ValueError("Unexpected roster")
    scores = []
    changes = []
    critique = []
    edits = []
    flags = []
    costs = []
    inputs = {}
    digests = {}
    for root in roots:
        p = read(root / "profile.json")
        if inputs.setdefault(p["profile"], p) != p:
            raise ValueError("Profiles changed across runs")
        if p["start"] != "2026-01-01" or p["end"] != end:
            raise ValueError("Observation window changed")
        s, d, r, e, f, c = process(root, verify)
        scores.extend(s)
        changes.extend(d)
        critique.append(r)
        edits.extend(e)
        flags.extend(f)
        costs.extend(c)
        digests[root.name] = hashlib.sha256(
            (root / "initial/records.json").read_bytes()
        ).hexdigest()
    save(
        out / "coverage.json",
        dict(
            completed=len(roots),
            planned=len(cases),
            pending=sorted(set(cases) - set(digests)),
            distinct_histories=len(set(digests.values())),
            input_hashes=digests,
            profiles=[
                {k: p[k] for k in ("profile", "age", "city", "job", "work_mode")}
                for p in inputs.values()
            ],
        ),
    )
    table(out / "edits.csv", edits, EDIT_FIELDS)
    table(out / "flags-only.csv", flags, FLAG_FIELDS)
    for title, rows, keys in [
        ("stages", scores, ["arm", "stage"]),
        ("transitions", changes, ["arm", "transition"]),
        ("reviews", critique, ["arm"]),
        ("costs", costs, ["arm", "phase"]),
    ]:
        table(out / (title + ".csv"), rows)
        table(out / (title + "-by-arm.csv"), grouped(rows, keys))
        table(out / (title + "-by-profile.csv"), grouped(rows, ["profile", *keys]))
        if groups:
            table(
                out / (title + "-by-group.csv"),
                grouped(
                    [dict(row, group=groups[row["profile"]]) for row in rows],
                    ["group", *keys],
                ),
            )
    print(
        len(roots),
        "completed histories",
        len(edits),
        "retained edits",
        len(flags),
        "flagged only",
    )


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("source", type=Path)
    args.add_argument("output", type=Path)
    args.add_argument("--partial", action="store_true")
    args.add_argument("--verify", action="store_true")
    opt = args.parse_args()
    report(opt.source, opt.output, partial=opt.partial, verify=opt.verify)
