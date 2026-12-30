"""Conservative coordinated repair of synthetic records, before the text critic.

The policy uses the generator's supplied commitments, intervals, and catalogue.
No benchmark flag or gold answer is an input.
"""

import re
from datetime import datetime as DT
from datetime import timedelta

from . import repair
from .behaviour import hours_for
from .planning import validate


def policy(plan, rows):
    """Only unspecific, nonrecurring generated appointments get short planning windows."""
    fixed = {r["id"] for r in plan["commitments"]}
    windows = {}
    for e in rows:
        if e["kind"] != "meeting" or e["id"] in fixed or e.get("series_id"):
            continue
        if re.search(
            r"\b(daily|weekly|fortnightly|monthly|quarterly|annual|fixed)\b",
            e["text"],
            re.I,
        ):
            continue
        t = DT.fromisoformat(e["start"])
        start = t.replace(hour=9, minute=0)
        stop = t.replace(hour=18, minute=0) + timedelta(days=1)
        windows[e["id"]] = [x.isoformat(timespec="minutes") for x in (start, stop)]
    return dict(plan, flexible=windows)


def mentions(plan, text):
    return {
        k
        for k, (n, _) in plan["contacts"].items()
        if re.search(r"\b" + re.escape(n) + r"\b", text, re.I)
    }


def keys(rows, k):
    return [x for x in rows if x.get("about") == k]


def attempt(plan, rows, changes, log, kind, evidence):
    old = validate(rows, plan)
    patch = {x["id"]: x for x in changes if x != old[x["id"]]}
    if not patch:
        return rows
    rec = dict(
        kind=kind, ids=sorted(patch), evidence=sorted(set(evidence)), accepted=False
    )
    log.append(rec)
    if any(x["id"] in patch for x in plan["commitments"]):
        rec["reason"] = "protected record"
        return rows
    trial = [patch.get(x["id"], x) for x in rows]
    try:
        repair.protected(plan, rows, trial)
    except (ValueError, TypeError, KeyError) as err:
        rec["reason"] = str(err)
        return rows
    rec.update(
        accepted=True,
        before=[old[k] for k in sorted(patch)],
        after=[patch[k] for k in sorted(patch)],
    )
    return trial


def align(plan, rows, log):
    """Match visits by both endpoints, never by the title or the nearest time."""
    for v in list(rows):
        if v["kind"] != "visit":
            continue
        events = [e for e in rows if repair.linked(v, e)]
        if len(events) != 1:
            continue
        e = events[0]
        if v.get("about") == e["id"]:
            continue
        if len([r for r in rows if repair.linked(r, e)]) != 1:
            continue
        if any(other["kind"] == "visit" for other in keys(rows, e["id"])):
            continue
        rows = attempt(
            plan, rows, [dict(v, about=e["id"])], log, "visit link", [e["id"], v["id"]]
        )
    for e in list(rows):
        if e["kind"] != "meeting":
            continue
        messages = [x for x in keys(rows, e["id"]) if x["kind"] == "message"]
        if not messages:
            continue
        senders = {x["contact"] for x in messages}
        named = mentions(plan, e["text"])
        contact = e.get("contact")
        # A participant can be inferred only from corroborating sources.
        if len(senders) == 1:
            sender = next(iter(senders))
            literal = {k for msg in messages for k in mentions(plan, msg["text"])}
            backed = (named == senders and not literal - senders) or (
                not named and literal == senders and not contact
            )
            if contact != sender and backed:
                rows = attempt(
                    plan,
                    rows,
                    [dict(e, contact=sender)],
                    log,
                    "participant link",
                    [e["id"]] + [m["id"] for m in messages],
                )
        event = validate(rows, plan)[e["id"]]
        contact = event.get("contact")
        if not contact or named - {contact}:
            continue
        for message in messages:
            msg_names = mentions(plan, message["text"])
            if message["contact"] != contact and (
                msg_names == {contact} or named == {contact} and not msg_names
            ):
                rows = attempt(
                    plan,
                    rows,
                    [dict(message, contact=contact)],
                    log,
                    "sender link",
                    [event["id"], message["id"]],
                )
    return rows


def available(plan, e, rows, conditioning):
    start, end = repair.interval(e)
    if (
        start.date() != end.date()
        or not plan["start"] <= str(start.date()) <= plan["end"]
    ):
        return False
    if start.weekday() >= 5 or str(start.date()) in plan.get("holiday_dates", []):
        return False
    if start.hour < 9 or (end.hour, end.minute) > (18, 0):
        return False
    if e["place"] != "online":
        hours = hours_for(plan, e["place"], start.date())
        if (
            not hours
            or start.strftime("%H:%M") < hours[0]
            or end.strftime("%H:%M") > hours[1]
        ):
            return False
    for other in [*rows, *conditioning]:
        if other["kind"] not in ("meeting", "health", "trip", "visit"):
            continue
        if other["id"] == e["id"] or other.get("about") == e["id"]:
            continue
        if repair.overlap(other, e):
            return False
        if (
            other["kind"] not in ("meeting", "visit")
            or other.get("place") == e["place"]
        ):
            continue
        a, b = repair.interval(other)
        if b.date() != start.date() and a.date() != end.date():
            continue
        gap = max(start - b, a - end)
        # Keep a buffer even next to an online appointment when relocating.
        if "online" in (other["place"], e["place"]):
            minutes = 30
        else:
            minutes = plan["min_transfer_minutes"].get(
                "-".join(sorted((e["place"], other["place"])))
            )
        if minutes is None or gap < timedelta(minutes=minutes):
            return False
    return True


def move_bundle(rows, e, new):
    """Move an interval and its linked visit and explicit invitations as one change."""
    old_t = DT.fromisoformat(e["start"])
    new_t = DT.fromisoformat(new["start"])
    changed = [new]
    if re.search(r"\b\d{1,2}:\d{2}|\d{4}-\d{2}-\d{2}", e["text"]):
        return None
    for child in keys(rows, e["id"]):
        if child["kind"] == "visit" and repair.linked(child, e):
            if re.search(r"\d{1,2}:\d{2}|\d{4}-\d{2}-\d{2}", child["text"]):
                return None
            changed.append(dict(child, start=new["start"], end=new["end"]))
        elif child["kind"] == "message":
            if DT.fromisoformat(child["start"]) >= new_t:
                return None
            text = child["text"]
            if re.search(
                r"\b(today|tomorrow|yesterday|morning|afternoon|evening|\w+day|am|pm)\b|\d\s*(am|pm)\b",
                text,
                re.I,
            ):
                return None
            # Require both date and time to be unambiguous. Never retime the sending itself.
            if re.findall(r"\d{4}-\d\d-\d\d", text) != [
                str(old_t.date())
            ] or re.findall(r"\b\d{1,2}:\d{2}\b", text) != [old_t.strftime("%H:%M")]:
                return None
            text = text.replace(str(old_t.date()), str(new_t.date())).replace(
                old_t.strftime("%H:%M"), new_t.strftime("%H:%M")
            )
            changed.append(dict(child, text=text))
        else:
            return None
    return changed


def reschedule(plan, rows, conditioning, log):
    fixed = {r["id"] for r in plan["commitments"]}
    blocks = [r for r in conditioning if r["kind"] == "health"]
    for k, bounds in sorted(plan.get("flexible", {}).items()):
        event = validate(rows, plan).get(k)
        if not event or event["kind"] != "meeting" or k in fixed:
            continue
        conflicts = [
            t["id"]
            for t in [*rows, *blocks]
            if t["kind"] in ("meeting", "trip", "health")
            and t["id"] != k
            and repair.overlap(event, t)
        ]
        if not conflicts:
            continue
        start, end = repair.interval(event)
        span = end - start
        a, b = map(DT.fromisoformat, bounds)
        options = []
        while a + span <= b:
            options.append(a)
            a += timedelta(minutes=30)
        for t in sorted(options, key=lambda t: (abs(t - start), t)):
            new = dict(
                event,
                start=t.isoformat(timespec="minutes"),
                end=(t + span).isoformat(timespec="minutes"),
            )
            if not available(plan, new, rows, blocks):
                continue
            updates = move_bundle(rows, event, new)
            if updates is None:
                continue
            rows = attempt(
                plan, rows, updates, log, "joint rescheduling", conflicts + [k]
            )
            break
        else:
            log.append(
                dict(
                    kind="joint rescheduling",
                    ids=[k],
                    evidence=conflicts,
                    accepted=False,
                    reason="no safe edit within the authorised window",
                )
            )
    return rows


DATE = r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)"


def reconcile(plan, rows, log):
    """Restore a single explicit meeting date or name in a single-counterpart notice."""
    index = validate(rows, plan)
    for msg in list(rows):
        if msg["kind"] != "message":
            continue
        event = index.get(msg.get("about"))
        if (
            not event
            or event["kind"] != "meeting"
            or event.get("contact") != msg["contact"]
        ):
            continue
        text = msg["text"]
        dates = re.findall(DATE, text)
        if (
            len(dates) == 1
            and len(re.findall(r"\b\d{1,2}:\d\d\b", text)) == 1
            and event["start"][11:16] in text
            and not re.search(
                r"\b(before|deadline|until|instead|originally|changed from|by|previously|\w+day)\b",
                text,
                re.I,
            )
        ):
            text = text.replace(dates[0], event["start"][:10])
        names = mentions(plan, text)
        if (
            len(names) == 1
            and msg["contact"] not in names
            and re.search(
                r"\b(with|joining|attending|counterpart|participant|only colleague)\b",
                text,
                re.I,
            )
            and not re.search(
                r"\b(replace|replacing|instead|except|absent|cannot|not|on behalf)\b",
                text,
                re.I,
            )
        ):
            old = plan["contacts"][next(iter(names))][0]
            text = re.sub(
                r"\b" + re.escape(old) + r"\b",
                plan["contacts"][msg["contact"]][0],
                text,
                flags=re.I,
            )
        rows = attempt(
            plan,
            rows,
            [dict(msg, text=text)],
            log,
            "invitation facts",
            [msg["id"], event["id"]],
        )
    return rows


def resolve(plan, rows, conditioning=()):
    log = []
    rows = align(plan, rows, log)
    rows = reschedule(plan, rows, conditioning, log)
    rows = reconcile(plan, rows, log)
    return rows, log
