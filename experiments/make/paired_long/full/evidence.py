"""Build the same cross-domain evidence from either RDF variant, with stable record IDs."""

from collections import Counter, defaultdict
from datetime import datetime as DT
from datetime import timedelta as TD

from paired_long.base import NG, P, S
from privpkg.generator.main import _KeepBNodeLabels
from privpkg.namespaces import LLMP
from rdflib import RDF, Dataset


def load(p):
    ds = Dataset()
    ds.parse(p, format="nquads", bnode_context=_KeepBNodeLabels())
    return ds


def val(g, n, p):
    return str(g.value(n, p) or "") if n else ""


def sorted_nodes(g, p, o):
    return sorted(set(g.subjects(p, o)), key=str)


def span(a, b):
    return (a[:10], b[:10])


def minutes(d):
    return d.hour * 60 + d.minute


def phase(e, d):
    return max(i for i, p in enumerate(e["contexts"]) if p["start"] <= d[:10])


def dt(s):
    return DT.fromisoformat(s[:19])


def conflicts(a, b, windows):
    return [z for s, t, z in windows if s < b and a < t]


def slots(d, duration, busy, lo=8, hi=21):
    day = dt(d[:10])
    return [
        (day + TD(minutes=m)).strftime("%H:%M")
        for m in range(60 * lo, 60 * hi - duration + 1, 15)
        if not conflicts(m - 5, m + duration + 5, busy)
    ]


def times(g):
    windows = defaultdict(list)
    keys = {}
    for n in sorted_nodes(g, RDF.type, S.Event):
        a, b = val(g, n, S.startDate), val(g, n, S.endDate)
        if not (a and b and "T" in a and "T" in b):
            continue
        if val(g, n, P.kind) == "commute":
            continue
        lab = val(g, n, S.name) or val(g, n, P.kind) or "scheduled event"
        if val(g, n, S.medicalSpecialty):
            lab = "medical appointment"
        key = (minutes(dt(a)), minutes(dt(b)) if a[:10] == b[:10] else 1440, lab)
        windows[a[:10]].append(key)
        keys[n] = key
    return windows, keys


def call_windows(g):
    rows = defaultdict(list)
    for n in sorted_nodes(g, RDF.type, P.CallEvent):
        s = val(g, n, S.startDate)
        q = int(float(val(g, n, P.callDuration) or 0))
        if s and "T" in s and q:
            m = minutes(dt(s))
            length = (q + 59) // 60
            rows[s[:10]].append((m, m + length, n))
    return rows


def clock(m):
    return f"{m // 60:02}:{m % 60:02}"


def overlaps(g):
    _, keys = times(g)
    rows = call_windows(g)
    # Titles can be edited. A call/event pair is identified by its two RDF identifiers.
    windows = defaultdict(list)
    for event, (s, t, _) in keys.items():
        windows[val(g, event, S.startDate)[:10]].append((s, t, str(event)))
    return {
        (str(n), d, clock(s), clock(t), event)
        for d, cs in rows.items()
        for a, b, n in cs
        for s, t, event in windows[d]
        if a < t and s < b
    }


def location(g, n):
    return val(g, n, S.name) or val(g, n, P.placeType) or ""


def gather(ds, e):
    g = ds.graph(NG["observed_pkg"])
    (me,) = g.subjects(RDF.type, LLMP.LLMPersona)
    busy, keys = times(g)
    cs = call_windows(g)
    people = [
        {r["uri"]: r["role"] for r in p["registry"].values()} for p in e["contexts"]
    ]
    index = {}
    narrative = []
    groups = defaultdict(list)
    acts = Counter()
    visits = Counter()
    calls = Counter()
    orders = Counter()
    trips = []
    away = {}
    tx = Counter()
    health = Counter()
    orders_by = defaultdict(list)
    for n in sorted_nodes(g, RDF.type, P.Trip):
        a, b = span(val(g, n, S.startDate), val(g, n, S.endDate))
        label = val(g, n, P.destination)
        trips.append(
            [a, b, label, val(g, n, P.travelPurpose), val(g, n, P.transportMode)]
        )
        for i in range((dt(b) - dt(a)).days + 1):
            away[(dt(a) + TD(days=i)).date().isoformat()] = [a, b, label]
    for n, (s, t, title) in keys.items():
        day = val(g, n, S.startDate)[:10]
        i = phase(e, day)
        cat = val(g, n, P.eventCategory)
        if cat == "personal":
            site = g.value(n, S.location)
            kind = val(g, site, P.placeType) or location(g, site)
            groups[i, title, kind].append(n)
        elif cat:
            acts[i, cat] += 1
        if val(g, n, S.medicalSpecialty):
            health[i] += 1
    for n in sorted_nodes(g, RDF.type, P.LocationVisit):
        k = val(g, n, P.visitPurpose)
        d = val(g, n, S.startDate)
        if not d:
            continue
        visits[phase(e, d), k] += 1
        if k in ["travel_depart", "commute_depart"] and "T" in d:
            v = g.value(n, P.arrivalVisit)
            if v:
                end = val(g, v, S.startDate)
                if end and d[:10] == end[:10] and dt(d) < dt(end):
                    busy[d[:10]].append((minutes(dt(d)), minutes(dt(end)), "journey"))
    for d, rows in cs.items():
        i = phase(e, d)
        for a, b, n in rows:
            role = people[i].get(str(g.value(n, P.callWith)), "other")
            calls[i, role] += 1
            busy[d].append((a, b, "call"))
            collision = [
                [clock(x), clock(y), l]
                for x, y, l in busy[d]
                if l not in ("call", "journey") and x < b and a < y
            ]
            if collision:
                uid = "C" + str(len(index))
                free = slots(d, b - a, busy[d] + [(x, y, "call") for x, y, _ in rows])
                free = sorted(free, key=lambda h: abs(minutes(dt(d + "T" + h)) - a))[:6]
                if free:
                    index[uid] = dict(
                        kind="call",
                        nodes=[str(n)],
                        data=[
                            d,
                            clock(a),
                            clock(b),
                            role,
                            val(g, n, P.callDirection),
                            collision,
                            sorted(free),
                        ],
                    )
    for n in sorted_nodes(g, RDF.type, S.Order):
        d = val(g, n, S.orderDate)
        if not d:
            continue
        i = phase(e, d)
        seller = val(g, n, S.seller)
        cat = val(g, n, P.orderCategory)
        orders[i, cat] += 1
        orders_by[i, seller, cat].append(n)
    for n in sorted_nodes(g, RDF.type, P.Transaction):
        d = val(g, n, S.orderDate)
        if not d:
            continue
        i = phase(e, d)
        cat = val(g, n, P.transactionCategory)
        tx[i, cat] += 1
        if (
            d[:10] in away
            and cat
            not in [
                "salary",
                "pension",
                "scholarship",
                "loan_repayment",
                "religious_donation",
                "transport_booking",
                "hotel_booking",
                "reimbursement",
            ]
            and "_tx_" in str(n)
        ):
            a, b, label = away[d[:10]]
            possible = []
            for shift in (-1, 1, -2, 2, -3, 3):
                day = (dt(a if shift < 0 else b) + TD(days=shift)).date().isoformat()
                if (
                    day >= e["contexts"][i]["start"]
                    and day <= e["end"]
                    and phase(e, day) == i
                    and day not in away
                    and dt(day).weekday() < 6
                ):
                    possible.append(day)
            if possible:
                index["T" + str(len(index))] = dict(
                    kind="payment",
                    nodes=[str(n)],
                    data=[
                        d[:10],
                        cat,
                        val(g, n, S.name),
                        val(g, n, S.price),
                        [a, b, label],
                        possible,
                    ],
                )
    for (i, title, venue), nodes in sorted(groups.items()):
        dat = [val(g, n, S.startDate) for n in nodes]
        roles = Counter(
            people[i].get(str(c), "other")
            for n in nodes
            for c in g.objects(n, S.attendee)
            if c != me
        )
        data = [
            i,
            title,
            venue,
            len(dat),
            min(dat)[:10],
            max(dat)[:10],
            Counter(int(s[11:13]) for s in dat),
            roles,
        ]
        index["R" + str(len(index))] = dict(
            kind="routine", nodes=list(map(str, nodes)), data=data
        )
    for (i, seller, cat), ns in sorted(orders_by.items()):
        dates = sorted(val(g, n, S.orderDate)[:10] for n in ns)
        index["O" + str(len(index))] = dict(
            kind="orders",
            nodes=list(map(str, ns)),
            data=[i, seller, cat, len(ns), dates[:4]],
        )
    for i, p in enumerate(e["contexts"]):
        select = lambda c: {k: v for (j, k), v in c.items() if j == i}
        x = {
            k: p[k]
            for k in [
                "start",
                "role",
                "home",
                "work_city",
                "employer",
                "work_mode",
                "transition",
                "commute_minutes",
                "interests",
            ]
        }
        if not p["employer"] and p["template"] != "student":
            x.update(work_mode=None, commute_minutes=0)
        x.update(
            activities=select(acts),
            visits=select(visits),
            payments=select(tx),
            online=select(orders),
            calls=select(calls),
            medical_appointments=health[i],
        )
        narrative.append(x)
    # A record for a quiet personal activity can be added in a free interval at home.
    # The planner picks dates and content, subject to the same evidence checks at commit time.
    return (
        dict(
            age=e["age_at_start"],
            country=e["country"],
            until=e["end"],
            phases=narrative,
            trips=trips,
        ),
        index,
        busy,
    )
