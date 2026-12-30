"""Apply a model decision as one transaction, including links, messages, visits and entity annotations."""

import re
from datetime import timedelta

from paired_long.base import NG, P, S
from paired_long.full.apply import apply_one, lit, require
from paired_long.full.evidence import clock, conflicts, dt, minutes, val
from rdflib import RDF, URIRef
from rdflib.namespace import FOAF


def social(ds, env, entry, edit):
    g = ds.graph(NG["observed_pkg"])
    ann = ds.graph(NG["benchmark_annotations"])
    i, title, site, _, first, last, _, roles = entry["data"]
    role, new = edit["old"].strip(), edit["value"].strip()
    require(role in roles and role != new, "missing or identical companion role")
    # A contact who accompanies someone is distinct from a service provider.
    # Keep the appointment, provider, primary participants and dated facts fixed.
    if re.search(
        "school|doctor|clinic|hospital|treatment|appointment|childcare|teacher|medical|drop-off",
        title,
        re.I,
    ):
        require(
            new != "solo"
            and role
            not in (
                "child",
                "parent",
                "teacher",
                "school teacher",
                "doctor",
                "pediatrician",
                "nurse",
                "specialist",
                "caregiver",
                "childminder",
            ),
            "required participant",
        )

    pool = [
        URIRef(c["uri"])
        for c in env["contexts"][i]["registry"].values()
        if c["role"] == new and c["type"] in ["family", "personal"]
    ]
    if new == "solo":
        who = None
    else:
        require(bool(pool), "no such contact in this phase")
        # Prefer an existing tie in this activity, with a stable tie break.
        who = min(
            pool, key=lambda u: (-sum(1 for _ in g.subjects(S.attendee, u)), str(u))
        )
        require(
            bool(g.value(who, FOAF.name)) and val(g, who, P.contactRole) == new,
            "unresolved contact",
        )
    changes = set()
    events = set()
    mails = set()

    def sub(gr, n, p, old, v):
        require(
            (n, p, old) in gr and (v is None or (n, p, v) not in gr),
            "stale participant reference",
        )
        changes.add((gr, n, p, old, v))

    for n in map(URIRef, entry["nodes"]):
        require(
            val(g, n, P.eventCategory) == "personal" and val(g, n, S.name) == title,
            "stale activity",
        )
        require(
            not g.value(n, S.medicalSpecialty)
            and not g.value(n, P.underRole)
            and not g.value(n, P.duringStudy),
            "typed clinical or professional record",
        )
        old_guests = [
            c for c in g.objects(n, S.attendee) if val(g, c, P.contactRole) == role
        ]
        if not old_guests:
            continue
        require(len(old_guests) == 1, "ambiguous existing participant")
        old = old_guests[0]
        require(
            not g.value(n, S.organizer) and not any(ann.subjects(P.mentionSource, n)),
            "organiser or explicit event mention",
        )
        require(who is None or (n, S.attendee, who) not in g, "duplicate guest")
        for pred in (S.attendee, P.involvesEntity):
            if (n, pred, old) in g:
                sub(g, n, pred, old, who)
        events.add(n)
        for z in g.subjects(S.about, n):
            if (z, RDF.type, P.LocationVisit) in g:
                continue
            require(new != "child", "cannot assign dependent child as message sender")
            require(
                who is not None
                and val(g, z, P.emailCategory) == "personal"
                and g.value(z, S.sender) == old,
                "dependent receipt or unsupported message",
            )
            prev = val(g, old, FOAF.name)
            name = val(g, who, FOAF.name)
            require(prev and val(g, z, P.senderName) == prev, "ambiguous sender")
            words = [s for s in prev.split() if len(s) > 2] + [role]
            for pred in (P.emailBody, S.name, S.description):
                require(
                    not any(
                        re.search(
                            r"\b" + re.escape(word) + r"\b", val(g, z, pred), re.I
                        )
                        for word in words
                    ),
                    "explicit name or role in prose",
                )
            for pred in (S.sender, P.involvesEntity):
                if (z, pred, old) in g:
                    sub(g, z, pred, old, who)
            label = g.value(z, P.senderName)
            sub(g, z, P.senderName, label, lit(name, label))
            for a in ann.subjects(P.mentionSource, z):
                if (a, P.mentionsEntity, old) not in ann:
                    continue
                surface = ann.value(a, P.surfaceForm)
                require(
                    ann.value(a, P.mentionField) == P.senderName
                    and str(surface) == prev,
                    "unsupported mention",
                )
                sub(ann, a, P.mentionsEntity, old, who)
                sub(ann, a, P.surfaceForm, surface, lit(name, surface))
            mails.add(z)
    require(bool(events), "no affected events")
    for gr, n, p, x, y in changes:
        gr.remove((n, p, x))
        if y is not None:
            gr.add((n, p, y))
    return dict(
        before=role,
        after=new,
        events=len(events),
        messages=len(mails),
        annotation_updates=sum(gr == ann for gr, *_ in changes),
        records=sorted(map(str, events | mails)),
        new_contact=str(who or ""),
    )


def routine(ds, env, entry, r, busy):
    # Generate the dependent event and visit from an open-ended proposal, without moving protected commitments.
    i, first, last = entry["data"]
    start = dt(r["day"] + "T" + r["at"])
    mins = r["duration"]
    freq = r["frequency"]
    n = r["repetitions"]
    # A dated action with zero repeat interval and no repeats denotes one occurrence.
    if freq == 0 and n == 0:
        n = 1
    require(
        10 <= mins <= 180 and 1 <= n <= 52 and (n == 1 or 1 <= freq <= 365),
        "invalid duration or recurrence",
    )
    valid = []
    skipped = []
    placed = []
    for j in range(n):
        t = start + timedelta(days=freq * j)
        d = str(t.date())
        if not first <= d <= last:
            skipped.append([d, "different life phase"])
            continue
        if any(s <= d <= e for s, e in env["contexts"][i]["blocked"]):
            skipped.append([d, "away or unavailable"])
            continue
        target = minutes(t)
        free = [
            m
            for m in range(7 * 60, 22 * 60 - mins + 1, 15)
            if abs(m - target) <= 90 and not conflicts(m - 30, m + mins + 30, busy[d])
        ]
        if not free:
            skipped.append([d, "no free interval"])
            continue
        m = min(free, key=lambda x: (abs(x - target), x))
        key = f"life_{r['seq']}_{j}"
        valid.append((key, [d, clock(m), "personal", r["day"]]))
    require(len(valid) > 0 and len(valid) * 2 >= n, "insufficient suitable days")
    # All occurrences refer to the same phase and address. Validate the first before adding any.
    ids = []
    for key, context in valid:
        result = apply_one(
            ds,
            env,
            {key: dict(nodes=[], data=context)},
            busy,
            dict(key=key, action="add_home", value=r["value"], duration=mins),
        )
        ids += result["records"]
        placed.append(context[:2])
    return dict(
        before="No such activity recorded",
        after=r["value"],
        events=len(placed),
        visits=len(placed),
        placed=placed,
        skipped=skipped,
        records=sorted(set(ids)),
    )


def shift(ds, entry, r, busy):
    g = ds.graph(NG["observed_pkg"])
    i, title, site, *_ = entry["data"]
    require(
        not re.search(
            "school|child|teacher|doctor|appointment|care|medical", title, re.I
        ),
        "protected appointment",
    )
    require(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", r["value"]), "invalid time")
    subs = []
    reserved = []
    hist = []
    seen = set()
    for n in map(URIRef, entry["nodes"]):
        require(
            val(g, n, P.eventCategory) == "personal" and val(g, n, S.name) == title,
            "stale activity",
        )
        prev = dt(val(g, n, S.startDate))
        end = dt(val(g, n, S.endDate))
        day = str(prev.date())
        at = dt(day + "T" + r["value"])
        stop = at + (end - prev)
        if at == prev:
            continue
        require(
            day not in seen
            and at.hour >= 7
            and at.date() == stop.date() == prev.date()
            and stop.hour < 23,
            "unavailable day",
        )
        seen.add(day)
        linked = list(g.subjects(S.about, n))
        require(
            len(linked) == 1 and (linked[0], RDF.type, P.LocationVisit) in g,
            "dependent correspondence or missing visit",
        )
        v = linked[0]
        require(
            not any(g.subjects(P.arrivalVisit, v)) and not g.value(v, P.arrivalVisit),
            "tied to a journey",
        )
        key = (minutes(prev), minutes(end), title)
        require(key in busy[day], "missing schedule")
        others = list(busy[day])
        others.remove(key)
        require(
            not conflicts(minutes(at) - 20, minutes(stop) + 20, others),
            "conflicting activity, call or journey",
        )
        for node in (n, v):
            for pred, t0, t1 in ((S.startDate, prev, at), (S.endDate, end, stop)):
                old = g.value(node, pred)
                require(old and dt(str(old)) == t0, "inconsistent event and visit")
                subs.append((node, pred, lit(t1.isoformat(), old)))
        reserved.append((day, key, (minutes(at), minutes(stop), title)))
        hist.append(clock(minutes(prev)))
    require(bool(subs), "no change")
    for z in subs:
        g.set(z)
    for d, k, t in reserved:
        busy[d].remove(k)
        busy[d].append(t)
    return dict(
        before=sorted(set(hist)),
        after=r["value"],
        events=len(hist),
        visits=len(hist),
        records=sorted({str(x[0]) for x in subs}),
    )


def apply(ds, env, items, busy, r):
    key = r["key"]
    action = r["action"]
    target = r["value"].strip()
    if action in ("date", "shift"):
        specific = r["day" if action == "date" else "at"].strip()
        require(
            not (specific and target and specific != target), "ambiguous time or date"
        )
        target = target or specific
        r["value"] = target
    require(
        key in items
        and 0 < len(target) <= 110
        and not re.search(r"https?://|@\w", target),
        "invalid target",
    )
    entry = items[key]
    require(
        entry["kind"]
        == {
            "routine": "phase",
            "companion": "routine",
            "activity": "routine",
            "shift": "routine",
            "retailer": "orders",
            "date": "payment",
        }[action],
        "incompatible target",
    )
    if action == "companion":
        return social(ds, env, entry, r)
    if action == "shift":
        return shift(ds, entry, r, busy)
    if action == "routine":
        return routine(ds, env, entry, r, busy)
    return apply_one(ds, env, items, busy, r)
