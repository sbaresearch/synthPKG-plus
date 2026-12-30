"""Matched study adapters. P never reads an S schedule or a reference answer."""

import calendar
import itertools
import math
import random
import statistics
from dataclasses import replace
from datetime import date, timedelta
from datetime import datetime as DT
from unittest.mock import patch

from privpkg.config.generation_config import DEFAULT_GEN_CONFIG
from privpkg.config.locale_config import get_locale
from privpkg.generator.calendar import add_work_calendar, recurring_series
from privpkg.generator.main import _build_narrative
from privpkg.generator.personas import PersonaFactory
from privpkg.generator.social_routines import history_options
from privpkg.namespaces import PRIVPKG as SP
from privpkg.namespaces import SCHEMA as S
from rdflib import RDF, Graph, URIRef

# Authored study inputs, not population estimates. Last three entries are
# conditional shares among grocery, leisure and transport purchases.
POOL = {
    "AT-academic_researcher": [38, 0.48, 0.24, 0.28],
    "AT-remote_employee": [36, 0.62, 0.28, 0.10],
    "DE-frequent_traveler": [42, 0.30, 0.20, 0.50],
    "DE-parent_caregiver": [24, 0.65, 0.15, 0.20],
    "FR-student": [18, 0.46, 0.42, 0.12],
    "FR-entrepreneur": [44, 0.44, 0.25, 0.31],
}
CONTACTS = {
    "c1": ["Alex", "team member"],
    "c2": ["Sam", "manager"],
    "c3": ["Charlie", "friend"],
    "c4": ["Robin", "client contact"],
}
VENUES = {"office": [7, 21], "cafe": [8, 19], "shop": [8, 20], "studio": [9, 22]}
CATEGORIES = ["grocery", "leisure", "transport"]
TYPES = [
    "meeting",
    "message",
    "purchase",
    "visit",
    "trip",
    "booking",
    "health",
    "sensor",
]
START = date(2026, 1, 1)


def profiles():
    cols = list(zip(*POOL.values()))
    scores = {
        k: [
            (x - statistics.mean(c)) / statistics.pstdev(c)
            for x, c in zip(v, cols)
            if statistics.pstdev(c)
        ]
        for k, v in POOL.items()
    }
    return min(
        (
            (a, b)
            for a, b in itertools.combinations(sorted(scores), 2)
            if a[:2] != b[:2]
        ),
        key=lambda pair: -math.dist(*(scores[k] for k in pair)),
    )


def setup(key, months, profile_seed=771, *, inputs=None):
    if not 1 <= months <= 12:
        raise ValueError("Use 1 to 12 complete months")
    end = date(2026, months, calendar.monthrange(2026, months)[1])
    country, template = key.split("-", 1)
    config = POOL[key] if inputs is None else inputs
    lc = get_locale(country)
    cfg = replace(
        DEFAULT_GEN_CONFIG,
        timeline=dict(
            DEFAULT_GEN_CONFIG.timeline,
            anchor_date=str(START),
            window_days=(end - START).days + 1,
            persona_offset_max_days=0,
            birthday_base_year=2026,
        ),
    )
    cfg = history_options(cfg, routines=True, persistent=True, venues=False)
    with patch(
        "privpkg.generator.personas._osm_grounded_locations",
        return_value=(None, None, {}),
    ):
        p = PersonaFactory(
            seed=profile_seed, locale_config=lc, generation_config=cfg
        ).generate(template)
    # Dated inputs are commitments, not generated outputs or copies of a query result.
    fixed = [
        dict(
            id="review",
            kind="meeting",
            start="2026-01-13T10:00",
            end="2026-01-13T11:00",
            contact="c1",
            place="online",
            text="Project review",
        ),
        dict(
            id="journey",
            kind="trip",
            start="2026-01-23T09:00",
            end="2026-01-25T18:00",
            place="Vienna",
            text="Exhibition",
        ),
    ]
    plan = dict(
        profile=key,
        age=p.age,
        job=p.job_title,
        city=p.city,
        work_mode=p.work_mode,
        start=str(START),
        end=str(end),
        weekly_hours=config[0],
        shares=dict(zip(CATEGORIES, config[1:])),
        contacts=CONTACTS,
        opening_hours=VENUES,
        holiday_dates=sorted(
            str(d) for d in lc.get_holidays(2026) if START <= d <= end
        ),
        meetings_per_quarter=cfg.calendar["meeting_count_90days"][template],
        series=recurring_series(p),
        commitments=fixed,
        targets="Include an invitation for review and a reservation and advance purchase for journey. "
        "Use the same participants and places as each commitment. Avoid local meetings while travelling or ill. "
        "Use roughly four example purchases per month. Times are local. Currency EUR.",
    )
    return p, plan


def day(stamp):
    return date.fromisoformat(stamp[:10])


def rule_records(p, plan, seed, ablate=False, *, coordinated=False):
    """Use the native SynthPKG+ meeting scheduler, with a bounded study projection."""
    from . import setting

    modern = plan.get("protocol") == 2
    timing = random.Random(seed + 11912)
    rng = random.Random(seed)
    p = replace(p, seed=seed)
    g = Graph()
    people = [
        dict(uri=URIRef("urn:contact:" + k), role=v[1], layer="friend", name=v[0])
        for k, v in plan["contacts"].items()
    ]
    rows = [dict(r) for r in plan["commitments"]]
    holiday = frozenset(map(date.fromisoformat, plan["holiday_dates"]))
    end = day(plan["end"])
    for mon in range(2, end.month + 1, 3):
        d = date(end.year, mon, rng.randint(3, 19))
        rows.append(
            dict(
                id=f"trip{mon}",
                kind="trip",
                place=rng.choice(["Prague", "Paris", "Rome"]),
                start=f"{d}T09:00",
                end=f"{d + timedelta(days=2)}T18:00",
                text="Short break" if modern and d.weekday() < 3 else "Weekend break",
            )
        )
    d = date(2026, rng.randint(1, end.month), rng.randint(2, 7))
    rows.append(
        dict(
            id="sick",
            kind="health",
            start=f"{d}T00:00",
            end=f"{d + timedelta(days=1)}T23:59",
            text="Sick leave",
        )
    )
    absent = [
        (day(r["start"]), day(r["end"]))
        for r in rows
        if r["kind"] in ("trip", "health")
    ]
    busy = [
        (DT.fromisoformat(r["start"]), DT.fromisoformat(r["end"]))
        for r in rows
        if r["kind"] == "meeting"
    ]
    add_work_calendar(
        g,
        p,
        _build_narrative(p, None, None),
        holidays=holiday,
        blocked_ranges=[] if ablate else absent,
        contact_registry=people,
        busy=[] if ablate else busy,
        **(setting.calendar_args(plan) if modern else {}),
    )
    for i, n in enumerate(sorted(set(g.subjects(RDF.type, S.Event)), key=str)):
        stamp = str(g.value(n, S.startDate))[:16]
        if day(stamp) > end:
            continue
        row = dict(
            id=f"e{i}",
            kind="meeting",
            start=stamp,
            end=str(g.value(n, S.endDate))[:16],
            text=str(g.value(n, S.name)),
            place="online"
            if str(g.value(n, SP.meetingMode)) == "virtual"
            else ("office" if str(g.value(n, SP.eventCategory)) == "work" else "cafe"),
        )
        if modern and row["place"] != "online":
            loc = g.value(n, S.location)
            if loc is not None:
                row["place"] = str(loc).split(":")[-1]
            elif p.archetype == "student":
                row["place"] = "campus"
            if "call" in row["text"].lower() and "onboarding" in row["text"].lower():
                row["text"] = "Client onboarding meeting"
        if g.value(n, S.organizer):
            row["contact"] = str(g.value(n, S.organizer)).split(":")[-1]
        if plan.get("journal_version") == 5:
            group = g.value(n, S.superEvent, any=False)
            if group is not None:
                row["series_id"] = str(g.value(group, S.identifier, any=False))
        rows.append(row)
    if modern:
        setting.add_personal(rows, plan, seed)
    if coordinated:
        from .participants import assign

        assign(rows, plan)
    for r in list(rows):
        if r["kind"] == "meeting":
            if "contact" in r:
                dt = max(
                    DT.combine(START, DT.min.time()),
                    DT.fromisoformat(r["start"]) - timedelta(days=1),
                )
                rows.append(
                    dict(
                        id="m" + r["id"],
                        kind="message",
                        start=setting.notice(r, timing, START)
                        if modern
                        else dt.isoformat(timespec="minutes"),
                        contact=r["contact"],
                        about=r["id"],
                        text="Invitation to " + r["text"],
                    )
                )
            if r["place"] != "online":
                rows.append(
                    dict(
                        id="v" + r["id"],
                        kind="visit",
                        start=r["start"],
                        end=r["end"],
                        place=r["place"],
                        about=r["id"],
                        text="Attend " + r["text"],
                    )
                )
        if r["kind"] == "trip":
            when = max(
                START,
                day(r["start"])
                - timedelta(days=timing.randint(3, 15) if modern else 6),
            )
            rows.append(
                dict(
                    id="b" + r["id"],
                    kind="booking",
                    start=f"{when}T10:00",
                    place=r["place"],
                    text="Train reservation",
                    about=r["id"],
                )
            )
            rows.append(
                dict(
                    id="p" + r["id"],
                    kind="purchase",
                    start=f"{when}T10:10",
                    amount=rng.randint(49, 120),
                    category="transport",
                    text="Train fare",
                    about=r["id"],
                )
            )
    for mon in range(1, end.month + 1):
        for j in range(4):
            cat = rng.choices(CATEGORIES, weights=list(plan["shares"].values()))[0]
            rows.append(
                dict(
                    id=f"buy{mon}_{j}",
                    kind="purchase",
                    amount=rng.randint(6, 80),
                    category=cat,
                    start=f"2026-{mon:02d}-{rng.randint(1, 28):02d}T12:15",
                    text=cat.title(),
                )
            )
    return rows


def validate(rows, plan):
    index = {x["id"]: x for x in rows}
    if len(index) != len(rows):
        raise ValueError("Duplicate record identifiers")
    import re

    for r in rows:
        kind = r["kind"]
        if kind not in TYPES or not re.fullmatch("[a-zA-Z0-9_-]+", r["id"]):
            raise ValueError("Unexpected category or identifier")
        if "series_id" in r:
            from journal_v5 import enabled, series_for

            if not enabled(plan) or not series_for(plan, r):
                raise ValueError("Unexpected meeting series")
        if set(r) - {
            "series_id",
            "kind",
            "id",
            "text",
            "start",
            "end",
            "place",
            "amount",
            "category",
            "contact",
            "about",
        }:
            raise ValueError("Unknown property")
        if not isinstance(r["text"], str) or not r["text"].strip():
            raise ValueError("Missing record text")
        for field in ("start", "end"):
            if (
                field == "end"
                and field not in r
                and kind not in ("meeting", "trip", "visit", "health")
            ):
                continue
            t = DT.fromisoformat(r[field])
            if (
                t.tzinfo
                or "T" not in r[field]
                or not START <= t.date() <= day(plan["end"])
            ):
                raise ValueError("Outside local study window")
        if "end" in r and DT.fromisoformat(r["end"]) <= DT.fromisoformat(r["start"]):
            raise ValueError("Nonpositive interval")
        if "contact" in r and r["contact"] not in plan["contacts"]:
            raise ValueError("Unknown contact")
        if kind == "message" and "contact" not in r:
            raise ValueError("Missing contact")
        if kind in ("meeting", "visit") and r.get("place") not in list(
            plan["opening_hours"]
        ) + (["online"] if kind == "meeting" else []):
            raise ValueError("Unknown meeting or visit location")
        if kind in ("trip", "booking") and r.get("place") not in [
            "Vienna",
            "Paris",
            "Prague",
            "Rome",
        ]:
            raise ValueError("Unknown destination")
        if kind == "purchase" and (
            r["category"] not in CATEGORIES
            or type(r["amount"]) not in (int, float)
            or not 0 < r["amount"] < 1e6
        ):
            raise ValueError("Invalid purchase")
        targets = {
            "message": ["meeting", "trip"],
            "visit": ["meeting"],
            "booking": ["trip"],
            "purchase": ["trip", "meeting"],
        }
        if "about" in r and index.get(r["about"], {}).get("kind") not in targets.get(
            kind, []
        ):
            raise ValueError("Broken or mistyped link")
    for fixed in plan["commitments"]:
        if any(index.get(fixed["id"], {}).get(k) != v for k, v in fixed.items()):
            raise ValueError("Fixed commitment changed")
    return index


KIND_FIELDS = {
    "trip": ["end", "place"],
    "health": ["end"],
    "meeting": ["end", "place", "contact"],
    "message": ["contact", "about"],
    "visit": ["end", "place", "about"],
    "purchase": ["category", "amount", "about"],
    "sensor": [],
    "booking": ["place", "about"],
}
GOAL = {
    "trip": "Only additional trips in the outline. Never repeat the Vienna commitment. Empty if none.",
    "health": "Only dated illness episodes in the outline. Empty if none.",
    "meeting": "Choose dated meetings following the supplied routine, holiday dates and constraints. Avoid absences. Exclude the fixed review.",
    "message": "Write short messages tied to meetings. Include the invitation for review during January.",
    "purchase": "Include spending and an advance ticket purchase before journey in January.",
    "sensor": "One illustrative daily step summary for this month in text.",
    "visit": "Include visits for physical meetings with matching place and dates. Never add online visits.",
    "booking": "Reservations only. Include a reservation for journey in January.",
}


def instruction(kind, month, *, include_series=False):
    fields = ["id", "kind", "start", "text"] + KIND_FIELDS[kind]
    if include_series and kind == "meeting":
        fields.append("series_id")
    return (
        f"Generate ONLY {kind} records for {month or 'the full observation window'}. "
        f'{GOAL[kind]} Return JSON {{"records":[...]}} or {{"records":[]}}. '
        f'Only fields {fields}. Every kind is exactly "{kind}". Each id is a short unique alphanumeric string. '
        "Never repeat earlier IDs. Use local YYYY-MM-DDTHH:MM timestamps. Use short labels for text. "
        "Allowed contact IDs c1,c2,c3,c4. Physical meeting and visit place is office, shop, cafe or studio. "
        "Remote meeting place is online. Trip and booking places are Vienna, Paris, Prague, Rome. "
        "Category is grocery, leisure or transport, amount is numeric EUR. Use about only for existing meeting "
        "or trip IDs. Omit unused properties. Do not copy records from other stages."
    )


def advance_notice(r, index, month):
    """Only an earlier notice for a shared meeting in this batch may cross months."""
    event = index.get(r.get("about"))
    return bool(
        event
        and event["kind"] == "meeting"
        and event["start"][:7] == month
        and r.get("contact")
        and r["contact"] == event.get("contact")
        and isinstance(r.get("start"), str)
        and r["start"][:7] < month
        and DT.fromisoformat(r["start"]) < DT.fromisoformat(event["start"])
    )


def admit_records(rows, proposals, plan, kind, month, rejected, *, allow_advance=True):
    """Keep well-formed siblings when a model repeats an ID from an earlier stage."""
    accepted = []
    index = {x["id"]: x for x in rows}
    for r in proposals:
        try:
            if (
                not isinstance(r, dict)
                or r.get("kind") != kind
                or (
                    month
                    and not str(r.get("start")).startswith(month)
                    and not (
                        kind == "message"
                        and allow_advance
                        and advance_notice(r, index, month)
                    )
                )
            ):
                raise ValueError("Wrong month or kind")
            if month and month[-2:] != "01":
                r = dict(r, id=f"m{month[-2:]}_{r['id']}")
            if kind == "meeting" and plan.get("journal_version") == 5:
                if not r.get("series_id"):
                    raise ValueError("Select a configured series or ad_hoc")
                if r["series_id"] == "ad_hoc":
                    r = {k: v for k, v in r.items() if k != "series_id"}
            validate(rows + accepted + [r], plan)
            if kind == "meeting" and any(
                f["kind"] == "meeting"
                and all(r[k] == f[k] for k in ("place", "start", "end"))
                and (
                    r["text"].casefold() == f["text"].casefold()
                    or r.get("contact") == f.get("contact")
                )
                for f in plan["commitments"]
            ):
                raise ValueError("Duplicate fixed meeting")
            accepted.append(r)
        except (ValueError, TypeError, KeyError, AttributeError) as err:
            rejected.append(
                dict(id=r.get("id") if isinstance(r, dict) else None, reason=str(err))
            )
    return accepted


def prompted(plan, call, *, coordinated=False):
    rows = [dict(r) for r in plan["commitments"]]
    windowed = getattr(call, "calendar_windows", False)
    policy = getattr(call, "notice_policy", "linked")
    if policy not in ("legacy", "admission_only", "linked", "safeguarded"):
        raise ValueError("Unknown notice policy")
    goals = call(
        "goals",
        "Elaborate goals and preferences in one JSON object with three short strings. Respect the fixed profile.",
        plan if not windowed else {k: v for k, v in plan.items() if k != "targets"},
    )
    outline = call(
        "outline",
        "Outline routines, travel and illness only within the supplied window. Use three short JSON strings.",
        dict(
            plan=plan
            if not windowed
            else {k: v for k, v in plan.items() if k != "targets"},
            goals=goals,
        ),
    )
    stages = [(None, "trip"), (None, "health")] + [
        (m, k)
        for m in range(1, day(plan["end"]).month + 1)
        for k in ("meeting", "message", "purchase", "sensor", "visit", "booking")
    ]
    for m, kind in stages:
        month = f"2026-{m:02d}" if m else None
        context = [
            r
            for r in rows
            if r["kind"] in ("trip", "health") or not m or r["start"].startswith(month)
        ]
        data = dict(
            plan=plan,
            goals=goals,
            outline=outline,
            earlier=context,
            month=month,
            kind=kind,
        )
        if windowed:
            # Required January records are targets for the dataset, not instructions
            # to generate the same records again in each subsequent month.
            data["plan"] = {k: v for k, v in plan.items() if k != "targets"}
            if m and m > 1:
                data["plan"]["commitments"] = [
                    r for r in plan["commitments"] if r["start"][:7] >= month
                ]
            if kind == "booking":
                booked = {r.get("about") for r in rows if r["kind"] == "booking"}
                data["earlier"] = [
                    r
                    for r in context
                    if r["kind"] == "trip"
                    and r["start"][:7] >= month
                    and r["id"] not in booked
                ]
                if not data["earlier"]:
                    continue
        if coordinated and kind == "message":
            data["shared"] = {
                x["id"]: x["contact"]
                for x in context
                if x["kind"] == "meeting" and x.get("contact")
            }
            if not data["shared"]:
                continue
        if coordinated and kind == "visit":
            data["sites"] = [
                x["id"]
                for x in context
                if x["kind"] == "meeting" and x["place"] != "online"
            ]
            if not data["sites"]:
                continue
        for attempt in range(3):
            prompt_text = instruction(
                kind, month, include_series=plan.get("journal_version") == 5
            )
            if plan.get("protocol") == 2:
                from .setting import prompt

                prompt_text = prompt(kind, month, prompt_text)
            if kind == "meeting" and plan.get("journal_version") == 5:
                prompt_text += (
                    " Set series_id to the matching ID from plan.series for each occurrence, "
                    "even if it moves to another time. Use ad_hoc for an unrelated appointment."
                )
            if "shared" in data:
                prompt_text += " Only invite to meetings listed in shared. Each value is the participant and sender for that meeting. A personal work block has no invitation. Send reminders only after the invitation."
            if "sites" in data:
                prompt_text += " Use the ids in sites exactly once each."
            if windowed:
                if m and m > 1:
                    for part in [
                        " Include an invitation for review during January.",
                        " and an advance ticket purchase before journey in January",
                        " Include a reservation for journey in January.",
                        " Use about for the advance train ticket, omit it for unrelated routine purchases.",
                    ]:
                        prompt_text = prompt_text.replace(part, "")
                if month and kind == "message" and policy in ("linked", "safeguarded"):
                    prompt_text += (
                        f" The month {month} refers to the meeting, not the sending date. "
                        f"Send invitations before the meeting, including in an earlier month "
                        f"if appropriate, but never before {START.isoformat()}. "
                        "Only use that meeting's participant. Return an empty array if none."
                    )
                elif month:
                    prompt_text += f" This request is for {month} only. No earlier records. If no such records are needed use an empty array."
                if kind in ("trip", "health"):
                    prompt_text += " A trip is a physical journey, never a booking, invitation, payment or reminder. Only add genuinely new episodes. With no additional episode in the outline, return an empty array."
            if policy == "safeguarded" and ("shared" in data or "sites" in data):
                from .safeguards import linked_batches

                linked_batches(rows, plan, month, data, prompt_text, call)
                break
            reply = call(f"{month}-{kind}-{attempt}", prompt_text, data)
            try:
                new = reply["records"]
                if plan.get("protocol") == 2 and isinstance(new, list):
                    rejected = []
                    kept = admit_records(
                        rows,
                        new,
                        plan,
                        kind,
                        month,
                        rejected,
                        allow_advance=policy != "legacy",
                    )
                    if coordinated and kind == "meeting":
                        from .participants import assign

                        assign(kept, plan, rows, call, month)
                    if "shared" in data:
                        for item in kept[:]:
                            if item.get("about") not in data["shared"]:
                                kept.remove(item)
                                rejected.append(
                                    dict(
                                        id=item["id"], reason="Not a shared appointment"
                                    )
                                )
                    if rejected and hasattr(call, "root"):
                        from .common import save

                        save(
                            call.root / "exclusions" / f"{month}-{kind}-{attempt}.json",
                            rejected,
                        )
                    if not kept and (rejected or data.get("rejected")):
                        if windowed and attempt == 2:
                            from .common import save

                            save(
                                call.root / "empty-stages" / f"{month}-{kind}.json",
                                dict(
                                    reason="No admissible records in three attempts",
                                    month=month,
                                    kind=kind,
                                ),
                            )
                            break
                        raise ValueError(
                            "No valid records after rejected output. "
                            + str(rejected[:3])
                        )
                    rows.extend(kept)
                    break
                if not isinstance(new, list) or any(
                    r["kind"] != kind
                    or (
                        m
                        and not r["start"].startswith(month)
                        and not (
                            kind == "message"
                            and policy != "legacy"
                            and advance_notice(r, {x["id"]: x for x in rows}, month)
                        )
                    )
                    for r in new
                ):
                    raise ValueError("Wrong month or kind")
                # Each later month sees only part of the history. Scope its local
                # IDs to that month so a repeated label cannot merge two events.
                # All references point to earlier, already resolved records.
                if m and m > 1:
                    new = [dict(r, id=f"m{m:02d}_{r['id']}") for r in new]
                validate(rows + new, plan)
                rows.extend(new)
                break
            except (TypeError, KeyError, ValueError) as e:
                if attempt == 2:
                    raise
                data.update(rejected=reply, reason=str(e))
    return rows
