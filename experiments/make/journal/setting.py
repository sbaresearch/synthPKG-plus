"""Common study inputs. All venues, hours and travel times are scenario assumptions."""

from dataclasses import replace
from datetime import date, timedelta
from itertools import combinations
from types import SimpleNamespace

from privpkg.calendar_rules import day_hours
from privpkg.generator.places import PlaceRef
from privpkg.generator.social_routines import history_options
from privpkg.generator.venues import transfer
from rdflib import URIRef

# A stable ID denotes a single site, not every place of that type in a city.
SITES = {
    "office": ("workplace", "workplace", [7, 21]),
    "cafe": ("cafe", "cafe", [8, 19]),
    "shop": ("shop", "supermarket", [8, 20]),
    "studio": ("studio", "club", [9, 22]),
    "client": ("client", "client_site", [7, 20]),
    "campus": ("campus", "university", [7, 22]),
}


def sites():
    points = {
        k: PlaceRef(key, URIRef("urn:site:" + k), k, kind)
        for k, (key, kind, _) in SITES.items()
    }
    points["home"] = PlaceRef("residence", URIRef("urn:site:home"), "Home", "home")
    return points


def prepare(p, plan):
    p = replace(
        p,
        generation_config=history_options(
            p.generation_config, routines=True, persistent=True, venues=True
        ),
    )
    points = sites()
    minutes = {
        "-".join(sorted((a, b))): int(
            transfer(p, points[a], points[b]).total_seconds() / 60
        )
        for a, b in combinations(SITES, 2)
    }
    # Compact weekly calendars. The values come from the locale's published
    # configuration when present, otherwise the authored bounds above.
    monday = date(2026, 1, 12)

    def bounds(k, when):
        raw = day_hours(p.country_code, SITES[k][1], when)
        if raw == "closed":
            return []
        if isinstance(raw, tuple):
            return [t.strftime("%H:%M") for t in raw]
        if raw == "open":
            return ["00:00", "24:00"]
        return [f"{h:02d}:00" for h in SITES[k][2]]

    weekly = {
        k: [bounds(k, monday + timedelta(days=i)) for i in range(7)] for k in SITES
    }
    exceptions = {
        d: {
            k: bounds(k, date.fromisoformat(d))
            for k in SITES
            if bounds(k, date.fromisoformat(d))
            != weekly[k][date.fromisoformat(d).weekday()]
        }
        for d in plan["holiday_dates"]
    }
    plan = dict(
        plan,
        protocol=2,
        opening_hours={k: v[2] for k, v in SITES.items()},
        weekly_hours_by_site={
            k: v
            for k, v in weekly.items()
            if any(h != [f"{i:02d}:00" for i in SITES[k][2]] for h in v)
        },
        holiday_hours={d: v for d, v in exceptions.items() if v},
        min_transfer_minutes=minutes,
        transfer_source="configured estimates, not measured routes",
        interests=["coffee with friends", "photography"]
        if p.archetype != "student"
        else ["study groups", "photography"],
        rules="One ID per local site. Weekly hours Mon-Sun override daily hours, [] means closed. No simultaneous meetings, including online. Record a physical visit per in-person meeting only. Lecture, seminar and tutorial venues are campus, client visits at client. Invitations precede meetings. Use different realistic lead times. Do not copy the fixed commitments. An invitation, a visit and the calendar entry are distinct records of one event.",
    )
    return p, plan


def calendar_args(plan):
    points = sites()
    life = SimpleNamespace(
        education_phases=[
            SimpleNamespace(start_date=date.fromisoformat(plan["start"]), end_date=None)
        ]
        if plan["profile"].endswith("-student")
        else []
    )
    return dict(places=tuple(points.values()), life_plan=life)


def prompt(kind, month, original):
    constraints = {
        "meeting": "Return a calendar of distinct meetings. Include the relevant weekly series and ad hoc meetings. Use contact for a named participant. No duplicate of the fixed review. Do not repeat even under a different id.",
        "message": "Create actual invitations sent before meetings. Use about=meeting ID and contact=participant ID. Do not invite anyone to a trip. Vary advance notice by purpose.",
        "visit": "Only for in-person meetings. Match exactly the venue and BOTH times. Always set about to the corresponding meeting ID. Never visit online meetings.",
        "booking": "One reservation per trip booked ahead of departure. Set about to the trip ID. Use the same destination.",
        "trip": "Label a trip a weekend only if it includes Saturday or Sunday.",
        "purchase": "Use about for the advance train ticket, omit it for unrelated routine purchases.",
    }
    return (
        original.replace(
            "office, shop, cafe or studio",
            "office, campus, client, shop, cafe or studio",
        )
        + " "
        + constraints.get(kind, "")
    )


def notice(event, rng, start_date):
    from datetime import datetime

    stamp = datetime.fromisoformat(event["start"])
    first = datetime.combine(start_date, datetime.min.time())
    recurring = any(
        w in event["text"].lower()
        for w in ("weekly", "monthly", "lecture", "seminar", "pipeline")
    )
    # Study assumptions, not estimated population distributions.
    advance = rng.randint(3, 9) if recurring else rng.choice([0, 1, 1, 2, 2, 3, 4])
    sent = (stamp - timedelta(days=advance)).replace(
        hour=rng.randint(8, 17), minute=rng.choice([0, 10, 15, 20, 30, 45])
    )
    if sent >= stamp:
        sent = stamp - timedelta(minutes=rng.randint(30, 180))
    if sent < first:
        sent = first + timedelta(
            seconds=max(
                0, int((stamp - first).total_seconds() * rng.uniform(0.35, 0.8))
            )
        )
    return sent.isoformat(timespec="minutes")


def add_personal(rows, plan, seed):
    """Sample a social or leisure meeting in an available slot, respecting travel."""
    from calendar import monthrange
    from datetime import datetime
    from random import Random

    rng = Random(seed + 102912)
    for m in range(1, date.fromisoformat(plan["end"]).month + 1):
        possible = [date(2026, m, k) for k in range(1, monthrange(2026, m)[1] + 1)]
        rng.shuffle(possible)
        for day in possible:
            if day.weekday() == 6 or day.isoformat() in plan["holiday_dates"]:
                continue
            if any(
                r["kind"] in ("trip", "health")
                and r["start"][:10] <= str(day) <= r["end"][:10]
                for r in rows
            ):
                continue
            site = rng.choice(["cafe", "studio"])
            label = (
                "Photography workshop"
                if site == "studio"
                else (
                    "Study group"
                    if "study groups" in plan["interests"]
                    else "Coffee with " + plan["contacts"]["c3"][0]
                )
            )
            t = datetime.combine(day, datetime.min.time()).replace(
                hour=17 if day.weekday() != 5 else 11
            )
            end = t + timedelta(hours=1)
            if any(
                r["kind"] == "meeting"
                and datetime.fromisoformat(r["start"]) < end + timedelta(minutes=30)
                and datetime.fromisoformat(r["end"]) > t - timedelta(minutes=30)
                for r in rows
            ):
                continue
            rows.append(
                dict(
                    kind="meeting",
                    id=f"social{m}",
                    text=label,
                    place=site,
                    contact="c3",
                    start=t.isoformat(timespec="minutes"),
                    end=end.isoformat(timespec="minutes"),
                )
            )
            break


def typed_text(record, candidate, idx):
    """Preserve record kind and sender roles even if the writer mixes genres."""
    import re

    text = candidate.strip()
    if record["kind"] == "meeting":
        if len(text) > 90 or re.search(
            r"\b(dear|please|invitation|invite you|regards|confirm my attendance)\b",
            text,
            re.I,
        ):
            return record["text"]
    if record["kind"] == "message":
        # The owner is anonymous and the RDF data already identify the sender.
        text = re.sub(r"^(?:Dear|Hi|Hello)\s+[^,\n]{1,48},\s*", "", text, flags=re.I)
        text = re.sub(
            r"\s*(?:best regards|kind regards|regards|sincerely|best wishes|yours truly)[,\s]+[^.\n]{1,48}\.?\s*$",
            "",
            text,
            flags=re.I,
        )
        target = idx.get(record.get("about"), {})
        if target.get("kind") == "meeting" and re.search(
            r"\b(confirm my attendance|I will attend|I accept|thanks for inviting)\b",
            text,
            re.I,
        ):
            return f"Please join {target['text']} on {target['start'][:10]} at {target['start'][11:16]} ({target['place']})."
        if target.get("kind") == "trip" and re.search(
            r"\b(invite you|confirm my attendance)\b", text, re.I
        ):
            return record["text"]
    return text or record["text"]
