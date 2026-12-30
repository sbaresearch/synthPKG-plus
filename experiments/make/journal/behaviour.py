"""Descriptive opportunities, evidence coverage and pre-run eligibility for v2.

Never feed these evaluation outputs to the model. The same ledger can be applied
retrospectively to archived records with an explicit shared venue configuration.
"""

import re
from collections import Counter, defaultdict
from datetime import datetime as DT
from datetime import timedelta
from itertools import combinations
from statistics import median

RULES = (
    "overlap",
    "away",
    "hours",
    "travel",
    "invitation",
    "booking",
    "visit_link",
    "participant",
    "weekend",
    "role_place",
    "contact_evidence",
    "message_date",
    "message_time",
    "message_person",
    "attendance",
    "weekly_slot",
    "trip_overlap",
    "illness",
)
# None of these diagnostics can establish human plausibility on its own.
# Separately calibrated screens require a frozen development registry before inference.
BASIS = {
    "schedule": (
        "overlap",
        "away",
        "hours",
        "travel",
        "invitation",
        "booking",
        "role_place",
        "illness",
        "weekend",
        "weekly_slot",
    ),
    "cross_record": (
        "visit_link",
        "participant",
        "message_date",
        "message_time",
        "message_person",
        "attendance",
        "contact_evidence",
    ),
    "screen": ("trip_overlap",),
}


def stated_day(text, year):
    """Unambiguous full dates or English month names in this single-year study."""
    import calendar

    names = {
        n.lower(): i
        for i in range(1, 13)
        for n in (calendar.month_name[i], calendar.month_abbr[i])
    }
    dates = set(re.findall(r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)", text))
    for expr, reverse in [
        (r"\b(\d{1,2})(?:th|st|nd|rd)?\s+([A-Za-z]+)\b", False),
        (r"\b([A-Za-z]+)\s+(\d{1,2})(?:th|st|nd|rd)?\b", True),
    ]:
        for match in re.finditer(expr, text, re.I):
            d, month = match.groups()[:: (-1 if reverse else 1)]
            if month.lower() not in names:
                continue
            supplied = re.match(r"^,?\s+(\d{4})\b", text[match.end() :])
            dates.add(
                f"{supplied[1] if supplied else year}-{names[month.lower()]:02}-{int(d):02}"
            )
    return next(iter(dates)) if len(dates) == 1 else None


def stated_time(text):
    times = set()
    for h, m, suffix in re.findall(r"\b(\d\d?):([0-5]\d)(?:\s*(am|pm)\b)?", text, re.I):
        if int(h) > 23 or (suffix and not 1 <= int(h) <= 12):
            continue
        hour = int(h) % 12 + 12 * (suffix.lower() == "pm") if suffix else int(h)
        times.add(f"{hour:02}:{m}")
    return next(iter(times)) if len(times) == 1 else None


def stamp(x, k="start"):
    return DT.fromisoformat(x[k])


def intersects(x, y):
    return stamp(x) < stamp(y, "end") and stamp(y) < stamp(x, "end")


def placekey(a, b):
    return "-".join(sorted((a, b)))


def hours_for(plan, key, day):
    if key not in plan["opening_hours"]:
        return None
    if key in plan.get("holiday_hours", {}).get(str(day), {}):
        return plan["holiday_hours"][str(day)][key]
    if key in plan.get("weekly_hours_by_site", {}):
        return plan["weekly_hours_by_site"][key][day.weekday()]
    return [f"{i:02d}:00" for i in plan["opening_hours"][key]]


def assess(rows, plan, conditioning=()):
    ids = {r["id"]: r for r in rows}
    ledger, details = {}, {}

    def record(rule, group, flag, context=()):
        key = "|".join([rule] + sorted(x["id"] for x in group))
        ledger[key] = flag if isinstance(flag, str) else "flag" if flag else "pass"
        if context:
            details[key] = sorted({x["id"] for x in context})

    by_kind = defaultdict(list)
    for r in rows:
        by_kind[r["kind"]].append(r)
    events = sorted(by_kind["meeting"], key=lambda x: (stamp(x), x["id"]))
    visits = by_kind["visit"]
    trips = by_kind["trip"]
    physical = [r for r in events if r["place"] != "online"]
    illnesses = [r for r in conditioning if r["kind"] == "health"]
    for x in physical:
        if illnesses:
            blocked = [r for r in illnesses if intersects(x, r)]
            record("illness", [x], bool(blocked), blocked)
    for x in trips:
        simultaneous = [a for a in trips if x != a and intersects(x, a)]
        if len(trips) > 1:
            record("trip_overlap", [x], bool(simultaneous), simultaneous)
    # Unattached visits can describe the very same meeting. Keep them out of
    # duplicate interval checks, but test them for hours and missing links.
    legs = sorted(
        physical
        + [
            r
            for r in visits
            if not r.get("about")
            and not any(r["place"] == x["place"] and intersects(r, x) for x in physical)
        ],
        key=lambda x: stamp(x),
    )
    conflicts = defaultdict(list)
    for i, x in enumerate(events):
        for y in events[i + 1 :]:
            if stamp(y) >= stamp(x, "end"):
                break
            if intersects(x, y):
                conflicts[x["id"]].append(y)
                conflicts[y["id"]].append(x)
    for x in events:
        others = conflicts[x["id"]]
        record("overlap", [x], bool(others), others)
        # New records have an explicit recurrence. Legacy title matches can
        # cover several slots and are retained only for earlier protocols.
        if plan.get("journal_version") == 5:
            from journal_v5 import series_for

            matches = series_for(plan, x)
        else:
            matches = [
                s
                for s in plan.get("series", [])
                if s["title"].casefold() in x["text"].casefold()
            ]
        slots = {
            (series["day_of_week"], series["hour"], 0)
            for series in matches
            if series["frequency"] == "weekly"
        }
        if slots:
            start = stamp(x)
            record(
                "weekly_slot",
                [x],
                (start.weekday(), start.hour, start.minute) not in slots,
            )
        mentioned = [
            k
            for k, (n, _) in plan["contacts"].items()
            if re.search(r"\b" + re.escape(n) + r"\b", x["text"], re.I)
        ]
        if mentioned:
            record(
                "contact_evidence",
                [x],
                "missing" if not x.get("contact") else x["contact"] not in mentioned,
            )
        if x["place"] != "online":
            vs = [v for v in visits if v.get("about") == x["id"]]
            record(
                "visit_link",
                [x],
                not any(
                    all(v[k] == x[k] for k in ["place", "start", "end"]) for v in vs
                ),
                vs,
            )
            if plan["profile"].endswith("-student") and re.search(
                r"\b(lecture|seminar|tutorial)\b", x["text"], re.I
            ):
                record("role_place", [x], x["place"] != "campus")
            if re.search(r"\bclient (meeting|visit)\b", x["text"], re.I):
                record("role_place", [x], x["place"] != "client")
    for x in legs:
        if trips:
            blocked = [t for t in trips if intersects(t, x)]
            record("away", [x], bool(blocked), blocked)
    for x, y in zip(legs, legs[1:]):
        if stamp(y).date() != stamp(x, "end").date():
            continue
        if x["place"] == y["place"] or intersects(x, y):
            record("travel", [x, y], "exception")
            continue
        bound = plan.get("min_transfer_minutes", {}).get(
            placekey(x["place"], y["place"])
        )
        if bound is None:
            record("travel", [x, y], "missing")
            continue
        # A simultaneous call is unavailable for travel. The scenario requires
        # a single uninterrupted gap, not the sum of scattered free minutes.
        a, b = stamp(x, "end"), stamp(y)
        occupied = [
            e
            for e in events
            if e["place"] == "online" and stamp(e, "end") > a and stamp(e) < b
        ]
        gaps = []
        cursor = a
        for e in occupied:
            gaps.append((stamp(e) - cursor).total_seconds())
            cursor = max(cursor, stamp(e, "end"))
        gaps.append((b - cursor).total_seconds())
        record("travel", [x, y], max(gaps) < 60 * bound, occupied)
    for v in visits:
        t = stamp(v)
        end = stamp(v, "end")
        hours = hours_for(plan, v["place"], t.date())
        if hours is None:
            record("hours", [v], "missing")
            continue

        def at(hm):
            h, m = map(int, hm.split(":"))
            return DT.combine(t.date(), DT.min.time()) + timedelta(hours=h, minutes=m)

        record("hours", [v], not hours or t < at(hours[0]) or end > at(hours[1]))
    leads = []
    for msg in by_kind["message"]:
        target = ids.get(msg.get("about"))
        if not target:
            record("invitation", [msg], "missing")
            continue
        if target["kind"] != "meeting":
            continue
        lead = (stamp(target) - stamp(msg)).total_seconds() / 60
        leads.append(lead)
        record("invitation", [msg], lead <= 0, [target])
        # These are single-contact invitations in the study, not arbitrary mail.
        record(
            "participant",
            [msg],
            msg["contact"] != target["contact"] if target.get("contact") else "missing",
            [target],
        )
        text = msg["text"]
        when = stated_day(text, stamp(target).year)
        clock = stated_time(text)
        record(
            "message_date",
            [msg],
            "missing" if when is None else when != target["start"][:10],
            [target],
        )
        if plan.get("journal_version") == 5:
            from journal_v5 import clock_status

            indicator = clock_status(text, target)
        else:
            indicator = "missing" if clock is None else clock != target["start"][11:16]
        record("message_time", [msg], indicator, [target])
        # A name alone may refer to a third party. Require a specific participant cue.
        names = [
            k
            for k, (n, _) in plan["contacts"].items()
            if re.search(
                r"\b(?:with|joining you[^.]*? is)\s+" + re.escape(n) + r"\b", text, re.I
            )
        ]
        record(
            "message_person",
            [msg],
            "missing"
            if len(names) != 1 or not target.get("contact")
            else names[0] != target["contact"],
            [target],
        )
        if target["place"] == "online":
            physical_cue = re.search(
                r"\b(?:meet (?:me )?in person|attend in person|bring [^.]*? to (?:my |the )?(?:office|conference room))\b",
                text,
                re.I,
            )
            virtual_cue = re.search(
                r"\b(?:online|video|virtual|remotely|webex|zoom|google meet)\b",
                text,
                re.I,
            )
            record(
                "attendance",
                [msg],
                True if physical_cue else False if virtual_cue else "missing",
                [target],
            )
    for b in by_kind["booking"]:
        t = ids.get(b.get("about"))
        record(
            "booking",
            [b],
            "missing" if not t else stamp(b) >= stamp(t) or b["place"] != t["place"],
            [t] if t else [],
        )
    for t in trips:
        if "weekend" in t["text"].lower():
            start = stamp(t).date()
            last = (stamp(t, "end") - timedelta(microseconds=1)).date()
            record(
                "weekend",
                [t],
                not any(
                    (start + timedelta(days=i)).weekday() >= 5
                    for i in range((last - start).days + 1)
                ),
            )
    counts = Counter(r["contact"] for r in events if r.get("contact"))
    n = sum(counts.values())
    stats = dict(
        meetings=len(events),
        physical_meetings=len(physical),
        invitations=len(leads),
        lead_24h=sum(v == 1440 for v in leads),
        median_lead_minutes=median(leads) if leads else None,
        distinct_lead_times=len(set(leads)),
        places=dict(Counter(v["place"] for v in visits)),
        contact_meetings=n,
        contacts=dict(counts),
        returning_contacts=sum(v > 1 for v in counts.values()),
        recurrent_share=(n - len(counts)) / n if n else None,
        weekday_meetings=sum(stamp(r).weekday() < 5 for r in events),
        weekend_meetings=sum(stamp(r).weekday() >= 5 for r in events),
        overlap_pairs=sum(len(v) for v in conflicts.values()) // 2,
        trip_pairs=sum(intersects(a, b) for a, b in combinations(trips, 2)),
        named_participants_without_links=sum(
            k.startswith("contact_evidence|") and v == "missing"
            for k, v in ledger.items()
        ),
    )
    return dict(
        ledger=ledger,
        detail=details,
        descriptives=stats,
        rules={
            k: dict(Counter(v for name, v in ledger.items() if name.split("|")[0] == k))
            for k in RULES
        },
    )


def eligibility(minimum, independent=None, threshold=20):
    if independent is None:
        independent = BASIS["screen"]
    if not set(independent) <= set(BASIS["screen"]):
        raise ValueError(
            "Generator constraints or cross-record checks cannot be independent screens"
        )
    independent = sorted(set(independent))
    available = [r for r in independent if minimum.get(r, 0) >= threshold]
    return dict(
        independent=list(independent),
        minimum_assessable=minimum,
        qualifying=available,
        threshold=threshold,
        eligible=len(available) >= 3,
    )
