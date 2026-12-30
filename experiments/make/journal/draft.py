"""Reconcile draft proposals before writing messages or instantiating the graph."""

import re
from collections import defaultdict
from datetime import datetime as DT
from datetime import timedelta

from . import coordinated, repair
from .planning import validate


def stamp(t):
    return t.isoformat(timespec="minutes")


def move(rows, e, start):
    """Retiming is permitted only for unambiguous draft bundles. Financial facts are immutable."""
    a, b = repair.interval(e)
    end = start + (b - a)
    if a == start:
        return [e]
    if re.search(r"\d\d:\d\d|\d{4}-\d\d-\d\d|\b\w+day\b", e["text"], re.I):
        return None
    changed = [dict(e, start=stamp(start), end=stamp(end))]
    for child in coordinated.keys(rows, e["id"]):
        if child["kind"] == "purchase":
            if not start <= DT.fromisoformat(child["start"]) < end:
                return None
        elif child["kind"] == "visit" and repair.linked(child, e):
            if re.search(r"\d\d:\d\d|\d{4}-\d\d-\d\d|\b\w+day\b", child["text"], re.I):
                return None
            changed.append(dict(child, start=stamp(start), end=stamp(end)))
        elif child["kind"] == "message":
            text = child["text"]
            if DT.fromisoformat(child["start"]) >= start or re.search(
                r"\b(today|tomorrow|yesterday|\w+day|morning|evening|afternoon|am|pm)\b",
                text,
                re.I,
            ):
                return None
            if re.findall(r"\d{4}-\d\d-\d\d", text) != [str(a.date())] or re.findall(
                r"\b\d{1,2}:\d\d\b", text
            ) not in ([], [a.strftime("%H:%M")]):
                return None
            changed.append(
                dict(
                    child,
                    text=text.replace(str(a.date()), str(start.date())).replace(
                        a.strftime("%H:%M"), start.strftime("%H:%M")
                    ),
                )
            )
        else:
            return None
    return changed


def reconcile(plan, raw):
    fixed = {r["id"]: r for r in plan["commitments"]}
    idx = validate([dict(r) for r in raw], plan)
    log = []
    # A transport leg or visit entirely inside a fixed trip to the same city is
    # a component of that itinerary. Keep its description in the proposal log.
    for r in list(idx.values()):
        if r["kind"] != "trip" or r["id"] in fixed:
            continue
        parents = [
            t
            for t in fixed.values()
            if t["kind"] == "trip"
            and t["place"] == r["place"]
            and t["start"] <= r["start"]
            and r["end"] <= t["end"]
        ]
        if len(parents) == 1:
            parent = parents[0]["id"]
            children = coordinated.keys(idx.values(), r["id"])
            if any(c["id"] in fixed for c in children):
                continue
            for c in children:
                c["about"] = parent
            del idx[r["id"]]
            log.append(
                dict(
                    action="itinerary_component",
                    proposal=r,
                    parent=parent,
                    relinked=[c["id"] for c in children],
                )
            )
    for r in idx.values():
        if r["kind"] != "booking" or r["id"] in fixed or not r.get("about"):
            continue
        t = idx[r["about"]]
        if r["start"] >= t["start"] and t["place"] == r["place"]:
            # Use an existing advance transport payment if available. Do not invent a payment.
            times = [
                c["start"]
                for c in coordinated.keys(idx.values(), t["id"])
                if c["kind"] == "purchase"
                and c["category"] == "transport"
                and c["start"] < t["start"]
            ]
            if times:
                log.append(
                    dict(
                        action="advance_booking",
                        id=r["id"],
                        old=r["start"],
                        new=min(times),
                    )
                )
                r["start"] = min(times)
    series = defaultdict(list)
    singles = []
    for r in idx.values():
        if r["kind"] != "meeting":
            continue
        a, b = repair.interval(r)
        explicit = plan.get("journal_version") == 5
        if explicit:
            from journal_v5 import series_for

            matches = series_for(plan, r)
        else:
            matches = [
                s
                for s in plan.get("series", [])
                if s["title"].casefold() == r["text"].casefold()
            ]
        slots = [
            (a + timedelta(days=s["day_of_week"] - a.weekday())).replace(
                hour=s["hour"], minute=0
            )
            for s in matches
            if s["frequency"] == "weekly"
        ]
        if not slots:
            if r["id"] not in fixed:
                singles.append(r)
            continue
        # Same title can occur at multiple times in one week. Never collapse
        # distinct scheduled occurrences. Leave ambiguous off-slot proposals alone.
        if len(set(slots)) > 1 and a not in slots:
            log.append(dict(action="ambiguous_series_slot", id=r["id"]))
            continue
        slot = a if a in slots else slots[0]
        series[
            (slot, r.get("series_id", r["text"]), r.get("contact"), r["place"], b - a)
        ].append(r)

    def try_time(e, start):
        bundle = move(list(idx.values()), e, start)
        if not bundle or any(c["id"] in fixed for c in bundle):
            return False
        if not coordinated.available(plan, bundle[0], list(idx.values()), ()):
            return False
        if start != DT.fromisoformat(e["start"]):
            log.append(
                dict(
                    action="reschedule",
                    id=e["id"],
                    old=e["start"],
                    new=stamp(start),
                    bundle=[c["id"] for c in bundle],
                )
            )
            idx.update({c["id"]: c for c in bundle})
        return True

    for (slot, *_), events in series.items():
        events.sort(
            key=lambda e: (e["id"] not in fixed, e["start"] != stamp(slot), e["start"])
        )
        winner = events[0]
        if winner["id"] in fixed:
            if winner["start"] != stamp(slot):
                continue
        elif not try_time(winner, slot):
            log.append(dict(action="unresolved_slot", id=winner["id"]))
            continue
        for e in events[1:]:
            bundle = [e] + coordinated.keys(idx.values(), e["id"])
            if any(c["id"] in fixed or c["kind"] == "purchase" for c in bundle):
                continue
            removed = [c["id"] for c in bundle]
            log.append(
                dict(
                    action="extra_series_proposal", kept=winner["id"], excluded=removed
                )
            )
            for k in removed:
                del idx[k]
    windows = coordinated.policy(plan, list(idx.values()))["flexible"]
    for e in singles:
        if e["id"] not in windows:
            continue
        if not any(
            r["kind"] in ("health", "trip", "meeting")
            and r["id"] != e["id"]
            and repair.overlap(r, e)
            for r in idx.values()
        ):
            continue
        a, b = repair.interval(e)
        lo, hi = map(DT.fromisoformat, windows[e["id"]])
        choices = [
            lo + timedelta(minutes=15 * j)
            for j in range(int((hi - lo - (b - a)).total_seconds() / 900) + 1)
        ]
        choices.sort(key=lambda t: (t.time() != a.time(), abs(t - a), t))
        if not any(try_time(e, t) for t in choices):
            log.append(dict(action="unresolved_absence_or_clash", id=e["id"]))
    out = list(idx.values())
    validate(out, plan)
    return out, log
