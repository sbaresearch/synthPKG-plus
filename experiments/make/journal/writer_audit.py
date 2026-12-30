"""Audit writer fidelity and protect verified draft facts during generation."""

import re

from .behaviour import assess
from .common import read, table
from .experiment import project


def check(raw, written):
    source = {r["id"]: r for r in raw}
    if set(source) != {r["id"] for r in written}:
        raise ValueError("Mismatched writer inputs")
    corrected = []
    log = []
    for r in written:
        original = source[r["id"]]
        event = source.get(r.get("about"))
        if any(original[k] != r.get(k) for k in original if k != "text"):
            raise ValueError("Writer changed a structured field")
        reasons = []
        if event and r["kind"] == "message" and event["kind"] == "meeting":
            for label, pat, expected in [
                ("date", r"\b\d{4}-\d{2}-\d{2}\b", event["start"][:10]),
                ("time", r"\b\d{2}:\d{2}\b", event["start"][11:16]),
            ]:
                old = re.findall(pat, original["text"])
                new = re.findall(pat, r["text"])
                # Only trust facts already grounded in the event.
                if old == [expected] and new != old:
                    reasons.append(label)

            def intent(text):
                return next(
                    (
                        k
                        for k in ["reminder", "invitation"]
                        if re.match(k + r"\b", text, re.I)
                    ),
                    None,
                )

            before, after = map(intent, [original["text"], r["text"]])
            if before and after and before != after:
                reasons.append("message type")
        if reasons:
            log.append(
                dict(
                    id=r["id"],
                    activity=r["about"],
                    reasons=", ".join(reasons),
                    written=r["text"],
                    restored=original["text"],
                )
            )
        corrected.append(original if reasons else r)
    return corrected, log


def report(previous, updated, out):
    summary = []
    trace = []
    for method, folder in [("previous", previous), ("updated", updated)]:
        for arm in ["S", "P"]:
            d = folder / ("DE-frequent_traveler_" + arm + "_01")
            plan = read(d / "profile.json")
            raw, _ = project(read(d / "schedule.json"))
            written = read(d / "initial/records.json")
            guarded, log = check(raw, written)
            trace.extend(dict(method=method, arm=arm, **row) for row in log)
            for phase, rows in [
                ("draft", raw),
                ("writer", written),
                ("optional_guard", guarded),
            ]:
                rules = assess(rows, plan)["rules"]
                entry = dict(
                    method=method,
                    arm=arm,
                    stage=phase,
                    restored=len(log) if phase == "optional_guard" else 0,
                )
                for k in ["message_date", "message_time"]:
                    for v in ["pass", "flag", "missing"]:
                        entry[k + "_" + v] = rules[k].get(v, 0)
                summary.append(entry)
    table(out / "writer-sensitivity.csv", summary)
    table(
        out / "writer-reversions.csv",
        trace,
        ["method", "arm", "id", "activity", "reasons", "written", "restored"],
    )
    return summary


def protect(plan, draft, written, *, replay_text_checks=False):
    """Guard the writer output against the linked draft. Protocol 5 understands intervals."""
    from .behaviour import stated_day, stated_time
    from .planning import validate

    source = validate(draft, plan)
    explicit = plan.get("journal_version") == 5
    improved = explicit or replay_text_checks
    if improved:
        from journal_v5 import times, time_veto, title_ok
    if set(validate(written, plan)) != set(source):
        raise ValueError("Writer coverage changed")
    result = []
    audit = []
    for r in written:
        original = source[r["id"]]
        if dict(r, text=original["text"]) != original:
            raise ValueError("Writer changed a structured field")
        event = source.get(original.get("about"))
        text = r["text"]
        reasons = []
        if (
            improved
            and r["kind"] == "meeting"
            and not title_ok(text)
            and title_ok(original["text"])
        ):
            reasons.append("unusable meeting title")
            text = original["text"]
        if (
            r["kind"] == "meeting"
            and (
                bool(r.get("series_id"))
                if explicit
                else any(
                    s["title"].casefold() in original["text"].casefold()
                    for s in plan.get("series", [])
                )
            )
            and text != original["text"]
        ):
            reasons.append("preserve series title")
            text = original["text"]
        if r["kind"] == "message" and event and event["kind"] == "meeting":
            day, clock = event["start"][:10], event["start"][11:16]
            before = original["text"]

            def intent(t):
                if re.search(r"\b(remind(?:er|ing)?|reminded)\b", t, re.I):
                    return "reminder"
                if re.search(r"\b(invit(?:e|ation|ed|ing))\b", t, re.I):
                    return "invitation"

            if intent(before) and intent(text) != intent(before):
                reasons.append("message type")

            def fields(t):
                if improved:
                    endpoints = times(t)
                    return stated_day(t, day[:4]), endpoints[0] if endpoints else None
                return stated_day(t, day[:4]), stated_time(t)

            old = fields(before)
            new = fields(text)
            for i, (tag, value) in enumerate([("date", day), ("time", clock)]):
                if improved and tag == "time":
                    veto = time_veto(before, text, event)
                    if veto:
                        reasons.append(veto)
                    continue
                if new[i] != value and (old[i] == value or new[i] is not None):
                    reasons.append(tag)
            if re.search(
                r"\b(today|tomorrow|yesterday)\b", text, re.I
            ) and not re.search(r"\b(today|tomorrow|yesterday)\b", before, re.I):
                reasons.append("relative date")
            if (
                re.search(r"\d{4}-\d\d-\d\d", text)
                and new[0] is None
                or re.search(r"\b\d\d?:\d\d", text)
                and new[1] is None
            ):
                reasons.append("ambiguous timestamp")
            if reasons:
                text = before
                # If only the message type failed, keep a verified interval even
                # when the safe draft consists only of a subject.
                if (
                    improved
                    and reasons == ["message type"]
                    and new[0] == day
                    and times(r["text"]) == (clock, event["end"][11:16])
                    and old == (None, None)
                    and times(before) == ()
                    and not re.search(
                        r"\d{4}-\d\d-\d\d|\btoday\b|\btomorrow\b|\byesterday\b",
                        before,
                        re.I,
                    )
                ):
                    text = (
                        before.rstrip().rstrip(".")
                        + f". {day} from {clock} to {event['end'][11:16]}."
                    )
                    reasons.append("retain verified interval")
            if fields(text) == (day, None) and not re.search(
                r"\d{1,2}\s*(?:am|pm)\b|\b\d\d?:\d\d", text, re.I
            ):
                text = text.rstrip().rstrip(".") + f". Start time: {clock}."
                reasons.append("supply scheduled time")
        if reasons:
            audit.append(
                dict(id=r["id"], reasons=reasons, written=r["text"], published=text)
            )
        result.append(dict(r, text=text))
    validate(result, plan)
    return result, audit


def restore_titles(rows, schedule):
    """For the title sensitivity analysis only. Preserve the frozen main output."""
    draft = {r["id"]: r for r in schedule}
    out, restored = [], []
    for row in rows:
        if row["kind"] == "meeting" and not any(c.isalnum() for c in row["text"]):
            title = draft[row["id"]]["text"]
            if any(c.isalnum() for c in title):
                restored.append(row["id"])
                row = dict(row, text=title)
        out.append(row)
    return out, restored
