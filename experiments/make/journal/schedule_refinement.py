"""Frozen follow-up protocol. Previous pilots remain executable without modification."""

import re
import threading
from collections import defaultdict
from datetime import datetime as DT
from datetime import timedelta

from . import behavioural_choices as bc
from . import behavioural_refinement as br
from . import coordinated, repair
from .behavioural_refinement import require
from .planning import validate

RDF_LOCK = threading.RLock()
REVIEW = (
    bc.REVIEW
    + """
Check attendance during trips, time conflicts, absence and travel as well as behavioural fit.
The groups are the editable activities. A recurring exception is just the indicated occurrence.
A trip blocks physical attendance during its interval. A purchase alone does not establish travel.
Prefer addressing clear conflicts over marginal improvements. Never infer that a generic role
is the only role a person can have."""
)
CHOOSE = (
    bc.CHOOSE
    + """
A start option is an exact local date and time. It preserves duration. Only the displayed
occurrence moves for an exception. The original slot is a usual time, not an absolute requirement
when a documented clash exists. Preserve all supporting records. If a previous selection failed,
consider its rejection reason and either choose one different offered option or KEEP."""
)
CHECK = (
    bc.CHECK
    + """
An individually authorised exception to a recurring time can be justified by a clash. Check
the actual interval, travel, invitation and counterpart, not only the weekday. Contact totals
are descriptions of the current calendar, not mandatory targets. Do not approve mere variety."""
)


def iso(t):
    return t.isoformat(timespec="minutes")


def collisions(row, rows, conditioning):
    return [
        x["id"]
        for x in rows + [v for v in conditioning if v["kind"] == "health"]
        if x["kind"] in {"meeting", "trip", "health"}
        and x["id"] != row["id"]
        and repair.overlap(row, x)
        and not (row["place"] == "online" and x["kind"] == "trip")
    ]


def eligible(plan, rows, flex, conditioning):
    current = br.groups(plan, rows, flex)
    fixed = {x["id"] for x in plan["commitments"]}
    repeats = defaultdict(list)
    for r in rows:
        if r["kind"] != "meeting":
            continue
        if r.get("series_id"):
            repeats["id", r["series_id"]].append(r)
            continue
        hits = [
            i
            for i, s in enumerate(plan.get("series", []))
            if br.signature(r["text"]) == br.signature(s["title"])
            and br.matches_slot(r, s)
        ]
        if len(hits) == 1:
            repeats["slot", hits[0]].append(r)
    for (mode, _), members in repeats.items():
        if mode == "slot" and (
            len(members) < 2 or len(set(r["start"] for r in members)) != len(members)
        ):
            continue
        targets = [
            r
            for r in members
            if r["id"] in flex
            and r["id"] not in fixed
            and collisions(r, rows, conditioning)
        ]
        if not targets:
            continue
        # A conflicting occurrence has priority. Do not present overlapping action groups.
        members = {r["id"] for r in members}
        current = {
            k: v for k, v in current.items() if not members.intersection(v["ids"])
        }
        for e in targets:
            current[e["id"]] = dict(
                ids=[e["id"]], fields=["start"], grouping="exception"
            )
    return current


def resay(text, a, b):
    # No time in a generic notice needs adding. Never guess what a relative phrase refers to.
    require(
        not re.search(
            r"\b(?:today|tomorrow|yesterday|tonight|morning|noon|afternoon|evening|midnight|am|pm|o'clock|before|until|deadline|instead|originally|next|last)\b|\d\s*(?:am|pm)\b",
            text,
            re.I,
        ),
        "relative or ambiguous time",
    )
    times = re.findall(r"(?<!\d)\d{1,2}:\d\d(?!\d)", text)
    require(not times or times == [a.strftime("%H:%M")], "unresolved time expression")
    if times:
        text = text.replace(times[0], b.strftime("%H:%M"))
    if a.date() != b.date():
        require(
            not re.search(
                r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b|\d[./]\d|\b\d+(?:st|nd|rd|th)\b",
                text,
                re.I,
            ),
            "unresolved date expression",
        )
        dates = re.findall(r"\b\d{4}-\d\d-\d\d\b", text)
        require(not dates or dates == [str(a.date())], "ambiguous date")
        if dates:
            text = text.replace(dates[0], str(b.date()))
        pat = r"\b(?:mon(?:day)?|tue(?:sday)?|wed(?:nesday)?|thu(?:rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)\b"
        names = re.findall(pat, text, re.I)
        if names:
            require(
                len(names) == 1 and names[0][:3].lower() == a.strftime("%a").lower(),
                "ambiguous weekday",
            )
            text = re.sub(
                pat, b.strftime("%a" if len(names[0]) == 3 else "%A"), text, flags=re.I
            )
    return text


def independent(purchase, field, old, new, plan):
    text = purchase["text"]
    if field == "contact":
        names = [plan["contacts"][x["contact"]][0] for x in [old, new]]
        return not any(
            re.search(r"\b" + re.escape(n) + r"\b", text, re.I) for n in names
        )
    if purchase.get("category") == "transport" or re.search(
        r"\b(ticket|reservation|train|taxi|fare|booking|deposit|parking|pass|hotel|flight|bus)\b|\d:\d",
        text,
        re.I,
    ):
        return False
    if field == "place":
        return not any(
            re.search(r"\b" + re.escape(site) + r"\b", text, re.I)
            for site in [old["place"], new["place"]]
        )
    # Even incidental purchases must remain on the same side of the activity.
    t = purchase["start"]
    if old["start"][:10] != new["start"][:10] and t[:10] in {
        old["start"][:10],
        new["start"][:10],
    }:
        return False
    return t < min(old["start"], new["start"]) or t >= max(old["end"], new["end"])


def change(plan, rows, g, field, value, flex, schedule):
    require(field in g["fields"], "locked field")
    source = validate(rows, plan)
    locked = {x["id"] for x in plan["commitments"]}
    require(not locked.intersection(g["ids"]), "fixed commitment")
    targets = set(g["ids"])
    purchases = [
        x for x in rows if x.get("about") in targets and x["kind"] == "purchase"
    ]
    health = [x for x in schedule if x["kind"] == "health"]
    if field != "start":
        core = [r for r in rows if r not in purchases]
        patch = br.change(plan, core, g, dict(field=field, value=value), flex, health)
        updated = {r["id"]: r for r in patch}
        result = [updated.get(r["id"], r) for r in rows]
    else:
        require(len(targets) == 1, "one time per occurrence")
        uid = g["ids"][0]
        old = source[uid]
        a, end = repair.interval(old)
        b = DT.fromisoformat(value)
        lo, hi = map(DT.fromisoformat, flex[uid])
        require(
            not b.tzinfo and b != a and lo <= b and b + (end - a) <= hi,
            "outside window",
        )
        if g["grouping"] == "exception":
            require(collisions(old, rows, health), "series change without conflict")
        linked = [r for r in rows if r.get("about") == uid and r["kind"] != "purchase"]
        require(
            all(c["kind"] in ("message", "visit") for c in linked),
            "unsupported evidence",
        )
        visits = [c for c in linked if c["kind"] == "visit"]
        require(
            (not visits and old["place"] == "online")
            or (len(visits) == 1 and repair.linked(visits[0], old)),
            "unresolved visit",
        )
        # No invented invitation. A recorded visit or invitation must accompany a move.
        require(linked, "no linked records")
        updates = {}
        for child in [old, *linked]:
            x = dict(child, text=resay(child["text"], a, b))
            if child["kind"] == "message":
                require(child["start"] < value, "late invitation")
            else:
                x.update(start=value, end=iso(b + (end - a)))
            updates[x["id"]] = x
        result = [updates.get(r["id"], r) for r in rows]
        event = updates[uid]
        require(
            coordinated.available(plan, event, result, health), "infeasible schedule"
        )
        # Without a known return time to the local venue, do not infer a trip-day transfer.
        if event["place"] != "online":
            require(
                not any(
                    t["kind"] == "trip"
                    and value[:10] in (t["start"][:10], t["end"][:10])
                    for t in rows
                ),
                "unverified intercity transfer",
            )
    idx = validate(result, plan)
    for x in purchases:
        key = x["about"]
        require(
            independent(x, field, source[key], idx[key], plan), "dependent purchase"
        )
    require(
        set(source) == set(idx)
        and all(v.get("about") == idx[k].get("about") for k, v in source.items()),
        "lost link",
    )
    return result


def options(plan, rows, g, flex, schedule):
    allowed = {}
    for field in g["fields"]:
        if field == "start":
            lo, hi = map(DT.fromisoformat, flex[g["ids"][0]])
            values = []
            while lo < hi:
                values.append(iso(lo))
                lo += timedelta(minutes=30)
        else:
            values = sorted(
                plan["contacts"] if field == "contact" else plan["opening_hours"]
            )
        for val in values:
            try:
                change(plan, rows, g, field, val, flex, schedule)
            except ValueError:
                continue
            allowed[field + "=" + val] = (field, val)
    return allowed


def guard(plan, before, after, rows, trial, g, schedule, field):
    # Keep raw weekly-slot deviations in the outputs. A justified exception is a departure
    # from routine, not a clash. All other invalidations remain vetoes.
    relaxed = dict(after, ledger=dict(after["ledger"]))
    if field == "start" and g["grouping"] == "exception":
        uid = g["ids"][0]
        a, b = [next(x for x in z if x["id"] == uid) for z in [rows, trial]]
        require(
            collisions(a, rows, schedule) and not collisions(b, trial, schedule),
            "unresolved occurrence",
        )
        key = "weekly_slot|" + uid
        if before["ledger"].get(key) == "pass" and relaxed["ledger"].get(key) == "flag":
            relaxed["ledger"][key] = "pass"
    br.preserved(before, relaxed)
    with RDF_LOCK:
        repair.protected(plan, rows, trial)


def show(plan, rows, groups, schedule):
    data = bc.compact(plan, br.context(plan, rows, groups, schedule), groups)
    data["trip_intervals"] = [
        [r["start"], r["end"], r["place"]] for r in rows if r["kind"] == "trip"
    ]
    for k, g in groups.items():
        item = data["groups"][k]
        item["permitted_fields"] = g["fields"]
        item["scope"] = g["grouping"]
        linked = [
            r for r in rows if r.get("about") in g["ids"] and r["kind"] == "purchase"
        ]
        if linked:
            item["related_purchases"] = [[x["start"], x["text"]] for x in linked]
    return data


def run(plan, rows, flex, schedule, call):
    with RDF_LOCK:
        base = score = br.audit(plan, rows, schedule)
    left = {
        f"G{i:02}": g
        for i, g in enumerate(eligible(plan, rows, flex, schedule).values(), 1)
    }
    log = []
    for turn in (1, 2):
        if not left:
            break
        info = show(plan, rows, left, schedule)
        issues = call(f"critic-{turn}", REVIEW, info)["concerns"]
        tasks = {x["group"]: x for x in issues if x["group"] in left}
        logentry = dict(round=turn, concerns=issues, attempts=[])
        log.append(logentry)
        successful = 0
        pending = {
            k: dict(reason=x["reason"], alternative=x["alternative"])
            for k, x in tasks.items()
        }
        for attempt in (1, 2):
            opts = {}
            for k, reason in pending.items():
                vals = options(plan, rows, left[k], flex, schedule)
                vals.pop(reason.get("rejected"), None)
                if vals:
                    opts[k] = dict(**reason, choices=["KEEP", *vals])
            if not opts:
                break
            view = show(plan, rows, left, schedule)
            selections = call(
                f"editor-{turn}-{attempt}", CHOOSE, dict(view, options=opts)
            )["selections"]
            candidates = {}
            logstep = dict(
                attempt=attempt, offered=list(opts), selections=selections, decisions=[]
            )
            logentry["attempts"].append(logstep)
            pending = {}

            def reject(d, reason):
                d["rejection"] = reason
                key = d["group"]
                pending[key] = dict(
                    reason=tasks[key]["reason"],
                    rejected=d["choice"],
                    verification_feedback=reason,
                )

            for k in opts:
                choices = [x for x in selections if x["group"] == k]
                if len(choices) != 1 or choices[0]["choice"] == "KEEP":
                    continue
                answer = choices[0]
                val = answer["choice"]
                g = left[k]
                d = dict(
                    group=k,
                    ids=g["ids"],
                    choice=val,
                    accepted=False,
                    scope=g["grouping"],
                )
                logstep["decisions"].append(d)
                if val not in opts[k]["choices"]:
                    reject(d, "value not offered for this group")
                    continue
                field, value = val.split("=", 1)
                try:
                    candidate = change(plan, rows, g, field, value, flex, schedule)
                    with RDF_LOCK:
                        test = br.audit(plan, candidate, schedule)
                    guard(plan, score, test, rows, candidate, g, schedule, field)
                    candidates[k] = dict(
                        A=view["groups"][k],
                        B=show(plan, candidate, {k: g}, schedule)["groups"][k],
                    )
                except ValueError as ex:
                    reject(d, str(ex))
            if not candidates:
                continue
            checks = call(
                f"verify-{turn}-{attempt}",
                CHECK,
                dict(history=view, proposals=candidates),
            )["verdicts"]
            logstep["verification"] = checks
            for d in logstep["decisions"]:
                k = d["group"]
                if k not in candidates:
                    continue
                decisions = [v for v in checks if v["group"] == k]
                if len(decisions) != 1 or not decisions[0]["accept"]:
                    reject(
                        d,
                        decisions[0]["reason"]
                        if len(decisions) == 1
                        else "indeterminate verification",
                    )
                    continue
                field, value = d["choice"].split("=", 1)
                try:
                    candidate = change(
                        plan, rows, left[k], field, value, flex, schedule
                    )
                    with RDF_LOCK:
                        test = br.audit(plan, candidate, schedule)
                    guard(plan, score, test, rows, candidate, left[k], schedule, field)
                except ValueError as ex:
                    reject(d, str(ex))
                    continue
                rows, score = candidate, test
                d["accepted"] = True
                successful += 1
                pending.pop(k, None)
        for k in tasks:
            left.pop(k, None)
        if not successful:
            break
    return rows, log, base, score


def decisions(log):
    return [
        dict(d, attempt=a["attempt"], round=t["round"])
        for t in log
        for a in t["attempts"]
        for d in a["decisions"]
    ]
