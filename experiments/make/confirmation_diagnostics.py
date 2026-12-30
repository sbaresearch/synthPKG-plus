"""Offline, post hoc diagnostics for the frozen v4 confirmation.

Run after replay_confirmation.py. No API calls or changes to the protocol.
"""

import argparse
import csv
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median

from journal import behaviour, experiment, measure, writer_audit
from journal.common import read, save, table
from journal.setting import typed_text

STAGES = ("schedule", "raw", "typed", "initial", "model", "revised")
FIELDS = ("message_date", "message_time", "message_person")
REMOTE = re.compile(
    r"\b(?:online|video|virtual|remotely|webex|zoom|google meet)\b", re.IGNORECASE
)


def range_matches(text, event):
    """Conservative diagnostic for two explicit clock readings and a known date."""
    times = re.findall(r"\b\d\d?:\d\d\b", text)
    if len(times) != 2 or re.search(r"\b(?:am|pm)\b", text, re.IGNORECASE):
        return False
    valid_day = behaviour.stated_day(text, event["start"][:4]) == event["start"][:10]
    return valid_day and times == [event["start"][11:16], event["end"][11:16]]


def location_cue(text, place):
    """Narrow diagnostic for remote language in an invitation to a physical venue."""
    if REMOTE.search(text):
        return "remote_cue"
    if re.search(r"\bat (?:the )?" + re.escape(place) + r"\b", text, re.IGNORECASE):
        return "venue_cue"
    return "unresolved"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def index(rows):
    by_id = {r["id"]: r for r in rows}
    require(len(by_id) == len(rows), "Repeated record ID")
    return by_id


def restore(h, plan, draft):
    """Read every actual writer response, including outputs changed by typed_text."""
    source = index(draft)
    fixed = {x["id"] for x in plan["commitments"]}
    expected = {
        k
        for k, r in source.items()
        if r["kind"] in {"meeting", "message"} and k not in fixed
    }
    answers = {}
    for f in sorted((h / "responses").glob("writer-*/*.json")):
        batch = read(f)["response"]["texts"]
        require(not answers.keys() & batch.keys(), f"Duplicate writer ID in {f}")
        answers.update(batch)
    require(expected == set(answers), f"Writer coverage mismatch in {h}")
    raw = [dict(r, text=answers.get(r["id"], r["text"])) for r in draft]
    cleaned = {k: typed_text(source[k], v, source) for k, v in answers.items()}
    typed = [dict(r, text=cleaned.get(r["id"], r["text"])) for r in draft]
    require(typed == read(h / "writer.json"), f"Writer replay differs in {h}")
    protected, guard = writer_audit.protect(plan, draft, typed)
    require(guard == read(h / "writer-log.json"), f"Writer audit differs in {h}")
    require(
        protected == read(h / "initial/records.json"), f"Initial replay differs in {h}"
    )
    require(protected == read(h / "structural/records.json"), f"Structural edit in {h}")
    rows = {
        "schedule": draft,
        "raw": raw,
        "typed": typed,
        "initial": protected,
        "model": read(h / "model/records.json"),
        "revised": read(h / "revised/records.json"),
    }
    for stage, group in rows.items():
        check = index(group)
        require(
            set(check) == set(source)
            and all(dict(check[k], text=v["text"]) == v for k, v in source.items()),
            f"Structured fields changed in {stage} for {h}",
        )
    return rows, index(guard), expected


def slots(plan, meeting):
    return {
        (s["day_of_week"], s["hour"], 0)
        for s in plan["series"]
        if s["frequency"] == "weekly"
        and s["title"].casefold() in meeting["text"].casefold()
    }


def check_time(meeting, valid):
    if not valid:
        return "absent"
    start = datetime.fromisoformat(meeting["start"])
    return "pass" if (start.weekday(), start.hour, start.minute) in valid else "flag"


def series_audit(plan, draft, actual):
    """Anchor a proxy for weekly membership to the pre-writer title and immutable meeting ID."""
    original = index([x for x in draft if x["kind"] == "meeting"])
    current = index([x for x in actual if x["kind"] == "meeting"])
    require(set(original) == set(current), "Meeting ID sets differ")
    for k, meeting in original.items():
        fixed, live = slots(plan, meeting), slots(plan, current[k])
        if fixed or live:
            yield {
                "id": k,
                "scheduled_title": meeting["text"],
                "title": current[k]["text"],
                "scheduled_time": meeting["start"],
                "time": current[k]["start"],
                "frozen_slots": str(sorted(fixed)),
                "current_slots": str(sorted(live)),
                "fixed": check_time(current[k], fixed),
                "dynamic": check_time(current[k], live),
            }


def transitions(a, b):
    for k in sorted(a.keys() | b.keys()):
        rule, ids = k.split("|", 1)
        yield rule, ids, a.get(k, "absent"), b.get(k, "absent")


def stages(h, out):
    plan, schedule = read(h / "profile.json"), read(h / "schedule.json")
    draft, _ = experiment.project(schedule)
    histories, guard, requested = restore(h, plan, draft)
    meta = {"history": h.name, "planner": h.name[-4]}
    keyed = {stage: index(rows) for stage, rows in histories.items()}
    scores = {}
    for stage, rows in histories.items():
        result = behaviour.assess(rows, plan, schedule)
        if stage in ("initial", "model", "revised"):
            archived = read(h / stage / "scores.json")
            require(
                result["ledger"] == archived["ledger"], f"Scores differ in {h}/{stage}"
            )
        scores[stage] = result["ledger"]
        for rule in behaviour.RULES:
            counts = result["rules"].get(rule, {})
            out["checks"].append(
                dict(
                    **meta,
                    stage=stage,
                    rule=rule,
                    **{
                        k: counts.get(k, 0)
                        for k in ("pass", "flag", "missing", "exception")
                    },
                )
            )
        rowsl = list(series_audit(plan, draft, rows))
        require(
            {
                "weekly_slot|" + r["id"]: r["dynamic"]
                for r in rowsl
                if r["dynamic"] != "absent"
            }
            == {k: v for k, v in scores[stage].items() if k.startswith("weekly_slot|")},
            "Weekly proxy differs from frozen rule",
        )
        out["meeting-slots"].extend(dict(**meta, stage=stage, **r) for r in rowsl)
        for method in ("dynamic", "fixed"):
            statuses = Counter(r[method] for r in rowsl)
            out["weekly"].append(
                dict(
                    **meta,
                    stage=stage,
                    method=method,
                    eligible=statuses["flag"] + statuses["pass"],
                    flagged=statuses["flag"],
                    added=sum(
                        r["dynamic"] != "absent" and r["fixed"] == "absent"
                        for r in rowsl
                    ),
                    dropped=sum(
                        r["dynamic"] == "absent" and r["fixed"] != "absent"
                        for r in rowsl
                    ),
                    changed_slot_set=sum(
                        r["dynamic"] != "absent"
                        and r["fixed"] != "absent"
                        and r["frozen_slots"] != r["current_slots"]
                        for r in rowsl
                    ),
                )
            )
    # Writer drafts have not yet been published as graphs. Materialise them offline
    # to check the same record links, reference answers and shapes as the initial graph.
    ref = read(h / "initial/scores.json")
    for stage in ("raw", "typed", "initial", "revised"):
        rows = histories[stage]
        report = (
            measure.evaluate(plan, rows, measure.graph(plan, rows), schedule)
            if stage in ("raw", "typed")
            else read(h / stage / "scores.json")
        )
        require(report["ledger"] == scores[stage], f"Ledger mismatch in {h}")
        out["formal"].append(
            dict(
                **meta,
                stage=stage,
                shacl=len(report["shacl"]),
                evidence_unchanged=report["evidence"] == ref["evidence"],
                correct=int(report["evidence"]["meeting_ok"])
                + int(report["evidence"]["trip_ok"]),
            )
        )
    for k in sorted(requested):
        meeting = keyed["schedule"].get(keyed["schedule"][k].get("about"), {})
        texts = {stage: rows[k]["text"] for stage, rows in keyed.items()}
        if meeting.get("kind") == "meeting":
            # Independently score the same all-message denominator in each stage.
            for stage, text in texts.items():
                matches = range_matches(text, meeting)
                previous = scores[stage]["message_time|" + k]
                out["time-sensitivity"].append(
                    dict(
                        **meta,
                        id=k,
                        stage=stage,
                        original=previous,
                        matching_range=matches,
                        with_ranges="pass"
                        if previous == "missing" and matches
                        else previous,
                    )
                )
            if meeting["place"] != "online":
                out["physical"].append(
                    dict(
                        **meta,
                        id=k,
                        place=meeting["place"],
                        **{
                            stage: location_cue(t, meeting["place"])
                            for stage, t in texts.items()
                        },
                    )
                )
            if "ambiguous timestamp" in guard.get(k, {}).get("reasons", []):
                out["ranges"].append(
                    dict(
                        **meta,
                        id=k,
                        start=meeting["start"],
                        end=meeting["end"],
                        match_before=range_matches(texts["typed"], meeting),
                        match_after=range_matches(texts["initial"], meeting),
                        written=texts["typed"],
                        published=texts["initial"],
                    )
                )
        out["texts"].append(
            dict(
                **meta,
                id=k,
                kind=keyed["schedule"][k]["kind"],
                event=meeting.get("id", ""),
                event_start=meeting.get("start", ""),
                contact=plan["contacts"].get(meeting.get("contact"), [""])[0],
                **texts,
                reasons=" | ".join(guard.get(k, {}).get("reasons", [])),
            )
        )
    for src, dst in (
        ("schedule", "raw"),
        ("raw", "typed"),
        ("typed", "initial"),
        ("raw", "initial"),
        ("initial", "model"),
        ("model", "revised"),
        ("initial", "revised"),
    ):
        for rule, ids, before, after in transitions(scores[src], scores[dst]):
            if before != after:
                out["transitions"].append(
                    dict(
                        **meta,
                        src=src,
                        dst=dst,
                        rule=rule,
                        ids=ids,
                        before=before,
                        after=after,
                    )
                )


def summarise(out):
    result = {}
    for planner in ("S", "P", "both"):

        def choose(name, planner=planner):
            return [
                x for x in out[name] if planner == "both" or x["planner"] == planner
            ]

        stats = result[planner] = {}
        for kind in ("message", "meeting"):
            r = [x for x in choose("texts") if x["kind"] == kind]
            stats[kind] = {
                "targets": len(r),
                "typed": sum(x["raw"] != x["typed"] for x in r),
                "guarded": sum(x["typed"] != x["initial"] for x in r),
                "reverted": sum(x["typed"] != x["initial"] == x["schedule"] for x in r),
                "appended": sum("supply scheduled time" in x["reasons"] for x in r),
                "revised": sum(x["initial"] != x["revised"] for x in r),
                "guard_reasons": Counter(
                    reason for x in r for reason in x["reasons"].split(" | ") if reason
                ),
            }
        for src, dst in (("raw", "initial"), ("initial", "revised")):
            changes = [
                x
                for x in choose("transitions")
                if x["src"] == src and x["dst"] == dst and x["rule"] in FIELDS
            ]
            flags = [x for x in changes if x["before"] == "flag"]
            stats[src + "_" + dst] = {
                "field_changes": Counter(
                    x["before"] + "_" + x["after"] for x in changes
                ),
                "messages_with_flags_changed": len(
                    {(x["history"], x["ids"]) for x in flags}
                ),
                "histories_with_flags_changed": len({x["history"] for x in flags}),
                "by_history": Counter(x["history"] for x in flags),
            }
        stats["weekly"] = {}
        for stage in STAGES:
            for method in ("dynamic", "fixed"):
                weekly = [
                    r
                    for r in choose("weekly")
                    if r["stage"] == stage and r["method"] == method
                ]
                stats["weekly"][stage + "_" + method] = dict(
                    **{
                        k: sum(r[k] for r in weekly)
                        for k in (
                            "eligible",
                            "flagged",
                            "added",
                            "dropped",
                            "changed_slot_set",
                        )
                    },
                    histories=sum(r["eligible"] > 0 for r in weekly),
                    affected=sum(r["flagged"] > 0 for r in weekly),
                )
    pairs = defaultdict(dict)
    for r in out["weekly"]:
        if r["method"] == "fixed" and r["stage"] == "initial" and r["eligible"]:
            pairs[r["history"][:-5]][r["planner"]] = r["flagged"] / r["eligible"]
    for persona, pair in sorted(pairs.items()):
        if "S" in pair and "P" in pair:
            out["matched"].append(
                dict(persona=persona, **pair, P_minus_S=pair["P"] - pair["S"])
            )
    ds = [x["P_minus_S"] for x in out["matched"]]
    result["matched_weekly"] = {
        "eligible": len(ds),
        "higher_P": sum(d > 0 for d in ds),
        "higher_S": sum(d < 0 for d in ds),
        "ties": ds.count(0),
        "median_P_minus_S": median(ds) if ds else None,
    }
    for planner in "SP":
        matched = [
            x
            for x in out["weekly"]
            if x["stage"] == "initial"
            and x["method"] == "fixed"
            and x["planner"] == planner
            and len(pairs[x["history"][:-5]]) == 2
        ]
        result["matched_weekly"][planner] = {
            k: sum(r[k] for r in matched) for k in ("flagged", "eligible")
        }
    result["ranges"] = {
        "triggered": len(out["ranges"]),
        "valid_before": sum(x["match_before"] for x in out["ranges"]),
        "valid_after": sum(x["match_after"] for x in out["ranges"]),
    }
    result["time_sensitivity"] = {
        s: {
            method: Counter(
                r[method] for r in out["time-sensitivity"] if r["stage"] == s
            )
            for method in ("original", "with_ranges")
        }
        for s in STAGES
    }
    result["physical"] = {
        "assessed": len(out["physical"]),
        "raw_to_initial": Counter(
            x["initial"] for x in out["physical"] if x["raw"] == "remote_cue"
        ),
        "initial_to_revised": Counter(
            x["revised"] for x in out["physical"] if x["initial"] == "remote_cue"
        ),
    }
    return result


def code_edits(base, out):
    """Join post hoc annotations to exact texts and accepted-round critic reasons."""

    def keyed(path):
        with path.open(newline="") as stream:
            data = list(csv.DictReader(stream))
        idx = {(x["arm"], x["history"], x["id"]): x for x in data}
        require(len(idx) == len(data), f"Duplicate coding key in {path}")
        return idx

    codes = keyed(Path(__file__).with_name("revision_codes.csv"))
    changes = keyed(base / "report/changes.csv")
    require(codes.keys() == changes.keys(), "Annotations do not cover the same edits")
    # Verify the full set of changed messages directly, including zero-change histories.
    actual = set()
    for h in sorted((base / "confirmation").glob("*_[SP]_01")):
        original = index(read(h / "initial/records.json"))
        for arm in ("standard", "A", "B", "C"):
            path = (
                h
                if arm == "standard"
                else base / "ablation/confirmation" / arm / h.name
            )
            revised = index(read(path / "revised/records.json"))
            require(set(revised) == set(original), f"Changed record set in {path}")
            batches = read(path / "decisions.json")
            for k, item in revised.items():
                if item == original[k]:
                    continue
                key = arm, h.name, k
                require(
                    key in codes and item["kind"] == "message", f"Uncoded change {key}"
                )
                actual.add(key)
                ann, row = codes[key], changes[key]
                require(
                    ann["before"] == row["before"] == original[k]["text"]
                    and ann["after"] == row["after"] == item["text"],
                    f"Different edit {key}",
                )
                event = original[item["about"]]
                require(
                    event["start"] == row["date"]
                    and event["place"] == row["place"]
                    and event["text"] == row["title"],
                    f"Wrong context for {key}",
                )
                reasons = [
                    f"Round {b['round']} - {issue['reason']}"
                    for b in batches
                    if k in b["accepted"]
                    for issue in b["issues"]
                    if issue["id"] == k
                ]
                require(reasons, f"No accepted round for {key}")
                out["revision-audit"].append(
                    dict(
                        **row,
                        category=ann["category"],
                        detail=ann["detail"],
                        rationale=ann["rationale"],
                        critic_reasons=" | ".join(reasons),
                    )
                )
    require(actual == set(codes), "Orphan annotations")
    summary = {}
    for arm in ("standard", "A", "B", "C"):
        rows = [r for r in out["revision-audit"] if r["arm"] == arm]
        summary[arm] = {
            "count": len(rows),
            "categories": Counter(r["category"] for r in rows),
            "affected_histories": len({r["history"] for r in rows}),
            "preferences": Counter(r["preferred"] for r in rows),
            "paired": Counter(r["factual_change"] for r in rows),
        }
        for h in sorted((base / "confirmation").glob("*_[SP]_01")):
            coded = [r for r in rows if r["history"] == h.name]
            counts = Counter(r["category"] for r in coded)
            out["revision-histories"].append(
                dict(
                    arm=arm,
                    history=h.name,
                    edits=len(coded),
                    **{
                        k: counts[k]
                        for k in sorted({c["category"] for c in codes.values()})
                    },
                )
            )
    return summary


def generate(base, dest):
    require(
        not dest.exists() or not any(dest.iterdir()), "Use a fresh output directory"
    )
    dirs = sorted((base / "confirmation").glob("*_[SP]_01"))
    require(
        len(dirs) == 24 and len({d.name[:-5] for d in dirs}) == 12,
        "Expected twelve pairs",
    )
    out = defaultdict(list)
    for h in dirs:
        stages(h, out)
    summary = summarise(out)
    summary["edits"] = code_edits(base, out)
    for name, rows in out.items():
        table(dest / (name + ".csv"), rows)
    save(dest / "summary.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("dest", type=Path)
    args = parser.parse_args()
    generate(args.base, args.dest)
