"""Colleague interactions for ordinary and multi-year personal histories.

All eligibility and selection takes place before projection. Reference answers
come from those decisions, never from querying the newly created edges.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import random
from collections import defaultdict
from datetime import date, datetime, timedelta, time
from pathlib import Path

import yaml
from rdflib import Dataset, Literal, RDF, URIRef, XSD
from privpkg.namespaces import NAMED_GRAPHS as NG, PRIVPKG as P, SCHEMA as S, LLMP

DAY = timedelta(days=1)
POLICY = Path(__file__).resolve().parents[1] / "config/social_temporal.yaml"


def day(value):
    return date.fromisoformat(value) if isinstance(value, str) else value


def stream(seed, *parts):
    key = "|".join(map(str, (seed, *parts)))
    return random.Random(int.from_bytes(hashlib.sha256(key.encode()).digest(), "big"))


def job_windows(p):
    if "windows" in p:
        yield from p["windows"]
        return
    jobs = [c for c in p["contexts"] if c["change"] != "move"]
    for i, c in enumerate(jobs):
        if c["employer"]:
            yield (
                c["employer"],
                day(c["start"]),
                (day(jobs[i + 1]["start"]) - DAY if i + 1 < len(jobs) else day(p["end"])),
            )


def overlaps(a, b):
    for (org, x, y), (other, l, r) in itertools.product(job_windows(a), job_windows(b)):
        if org == other and max(x, l) <= min(y, r):
            yield org, max(x, l), min(y, r)


def read_calendar(g, plan, modes, *, extended=False):
    """Build the availability index from a person's own recorded commitments."""
    busy = defaultdict(list)
    away = set()
    me = URIRef(plan["uri"])
    trips = (
        ((t, g.value(t, P.travelDeparture)) for t in g.objects(me, P.hasTrip))
        if extended
        else g.subject_objects(P.travelDeparture)
    )
    for trip, start in trips:
        if start is None:
            continue
        end = g.value(trip, P.travelReturn)
        if end:
            a, b = start.toPython(), end.toPython()
            away.update(a + DAY * i for i in range((b - a).days + 1))
    candidates = []
    for ev in sorted(g.objects(URIRef(plan["uri"]), P.hasEvent)):
        first, last = g.value(ev, S.startDate), g.value(ev, S.endDate)
        if not first:
            continue
        start = first.toPython()
        if type(start) is date:
            # Date-only tutorials and appointments have no assigned slot. Exclude
            # those dates from new commitments, but not derived commute dates.
            if "/tutorial/" in str(ev) or "/appointment/" in str(ev):
                away.add(start)
            continue
        if not last or type(last.toPython()) is not datetime or last.toPython() <= start:
            away.add(start.date())
            continue
        end = last.toPython()
        if extended:
            block(busy, start, end)
        else:
            busy[start.date()].append((start, end))
        if (
            str(g.value(ev, P.eventCategory)) == "work"
            and str(g.value(ev, P.meetingMode)) in modes
            and start.date() == end.date()
        ):
            candidates.append((ev, start, end))
    schedule = dict(candidates=candidates, busy=busy, away=away)
    if extended:
        enrich(g, me, schedule)
    return schedule


def choose_legacy(people, schedules, seed, cap):
    """Replay the original virtual-meeting policy for historical comparisons only."""
    ledger, selected, assigned = [], [], set()
    for a, b in itertools.combinations(people, 2):
        windows = list(overlaps(a, b))
        if not windows:
            continue
        for host, guest in [(a, b), (b, a)]:
            source, target = schedules[host["id"]], schedules[guest["id"]]
            options = []
            for ev, start, end in source["candidates"]:
                on = start.date()
                if ev in assigned or on in source["away"] or on in target["away"]:
                    continue
                match = next((w for w in windows if w[1] <= on <= w[2]), None)
                if match is None or any(start < y and end > x for x, y in target["busy"][on]):
                    continue
                options.append((ev, start, end, match))
            r = stream(seed, "colleagues", host["id"], guest["id"])
            r.shuffle(options)
            taken = 0
            for ev, start, end, (org, first, last) in options:
                if taken >= cap:
                    break
                if any(start < y and end > x for x, y in target["busy"][start.date()]):
                    continue
                target["busy"][start.date()].append((start, end))
                assigned.add(ev)
                selected.append(
                    dict(
                        host=host["uri"],
                        guest=guest["uri"],
                        event=str(ev),
                        date=start.isoformat(),
                        employer=org,
                        first=str(first),
                        last=str(last),
                    )
                )
                taken += 1
            ledger.append(
                dict(host=host["id"], guest=guest["id"], candidates=len(options), selected=taken)
            )
    return ledger, selected


def emit(people, selected, contacts=(), interactions=()):
    ds = Dataset()
    g, ann = ds.graph(NG["observed_pkg"]), ds.graph(NG["benchmark_annotations"])
    people = {p["uri"]: p for p in people}
    for entry in selected:
        a, b, ev = [URIRef(entry[k]) for k in ("host", "guest", "event")]
        node = URIRef(f"{ev}/attendance/{people[str(b)]['id']}")
        # A reference to the original source event and the two participants, kept
        # separate from the links that answer a question in the observed graph.
        for pred, obj in [
            (RDF.type, P.BenchmarkQuestion),
            (P.forPersona, a),
            (
                P.nlQuestion,
                Literal(
                    f"Which activity did {people[str(a)]['id']} and {people[str(b)]['id']} share at {entry['date']}, and how were they related?",
                    lang="en",
                ),
            ),
            (P.answerType, Literal("table", datatype=XSD.string)),
            (P.goldAnswer, Literal(json.dumps([[str(ev), "colleague"]]), datatype=XSD.string)),
            (S.about, ev),
            (S.participant, a),
            (S.participant, b),
            (P.sparqlQuery, Literal(query(a, b, entry["date"]), datatype=XSD.string)),
        ]:
            ann.add((node, pred, obj))
        ann.add((b, P.coMeetingWith, a))
        add_relation(g, people, entry)
        if entry.get("mode") == "in_person":
            add_visit(g, entry)
        g.add((b, P.hasEvent, ev))
        g.add((ev, S.attendee, b))
        g.add((ev, P.crossPersonaLink, Literal(True)))
    for contact in contacts:
        add_relation(g, people, contact)
    for item in interactions:
        project_message(g, ann, people, item)
    return ds


def add_relation(g, people, entry):
    a, b = [URIRef(entry[k]) for k in ("host", "guest")]
    for owner, contact in [(a, b), (b, a)]:
        op = people[str(owner)]
        phase = max(i + 1 for i, c in enumerate(op["contexts"]) if c["start"] <= entry["first"])
        phase_node = op["contexts"][phase - 1].get("phase", f"{owner}_phase_{phase}")
        rel = URIRef(f"{owner}_rel_peer_{people[str(contact)]['id']}_{entry['first']}")
        g.add((owner, P.hasPersonalRelationship, rel))
        for pred, obj in [
            (RDF.type, P.PersonalRelationship),
            (P.relPerson, owner),
            (P.relContact, contact),
            (P.relationshipType, Literal("colleague", datatype=XSD.string)),
            (P.interactionIntensity, Literal("occasional", datatype=XSD.string)),
            (P.introducedIn, URIRef(phase_node)),
            (S.startDate, Literal(day(entry["first"]))),
        ]:
            g.add((rel, pred, obj))
        if entry["last"] < op["end"] or "windows" in op:
            g.add((rel, S.endDate, Literal(day(entry["last"]))))


def query(a, b, when):
    return f"""PREFIX p: <{P}>
PREFIX s: <{S}>
PREFIX xsd: <{XSD}>
SELECT DISTINCT ?event ?relationship WHERE {{
  <{a}> p:hasPersonalRelationship ?rel ; p:hasEvent ?event .
  ?rel p:relContact <{b}> ; p:relationshipType ?relationship ; s:startDate ?start .
  OPTIONAL {{ ?rel s:endDate ?end }}
  <{b}> p:hasEvent ?event .
  ?event s:attendee <{a}>, <{b}> ; s:startDate "{when}"^^xsd:dateTime .
  FILTER(?start <= "{when[:10]}"^^xsd:date && (!BOUND(?end) || ?end >= "{when[:10]}"^^xsd:date))
}}"""


# The streaming reader of large exports loads only these predicates plus calendar times.
INDEX_TERMS = (
    P.hasTrip,
    P.hasSickLeave,
    P.hasLocationVisit,
    P.visitPurpose,
    P.visitedPlace,
    P.arrivalVisit,
    P.hasCall,
    P.callDuration,
    LLMP.hasFullName,
    P.placeType,
    P.hasEmploymentRole,
    P.underRole,
    P.kind,
    S.about,
    S.location,
    S.addressLocality,
    S.worksFor,
    S.name,
    S.attendee,
    P.meetingPlatform,
)


def load_policy(path=POLICY):
    rules = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    validate_policy(rules)
    return rules


def validate_policy(rules):
    keys = {"modes", "relationship_probability", "call_seconds", "work_hours"}
    for kind in ("meeting", "email", "call"):
        keys.update((kind + "_count", kind + "_probability"))
    if not isinstance(rules, dict):
        raise ValueError("Provide a social policy mapping")
    if set(rules) != keys:
        raise ValueError(f"Unknown or missing social settings: {set(rules) ^ keys}")
    for key, value in rules.items():
        if key == "modes":
            if (
                not isinstance(value, list)
                or not value
                or not set(value) <= {"virtual", "in_person"}
            ):
                raise ValueError("Choose virtual and/or in_person meetings")
        elif key.endswith("_probability"):
            if type(value) not in (int, float) or not 0 <= value <= 1:
                raise ValueError(f"Expected probability for {key}")
        elif (
            not isinstance(value, list)
            or len(value) != 2
            or any(type(v) != int or v < 0 for v in value)
            or value[0] > value[1]
        ):
            raise ValueError(f"Invalid inclusive range: {key}")
    a, b = rules["work_hours"]
    if (
        not a < b <= 24
        or not 0 < rules["call_seconds"][0] <= rules["call_seconds"][1] <= (b - a) * 3600
    ):
        raise ValueError("Invalid working hours or call duration")


def block(index, left, right):
    for i in range((right.date() - left.date()).days + 1):
        index[left.date() + i * DAY].append((left, right))


def enrich(g, me, cal):
    """Add absences, calls, visits and travel legs. Visits at a meeting are not extra commitments."""

    def value(node, pred):
        obj = g.value(node, pred)
        return obj.toPython() if obj is not None else None

    def site(place):
        if place is None or str(g.value(place, P.placeType)) not in {"workplace", "university"}:
            return None
        return str(place)

    taken = cal["busy"]
    cal["name"] = str(g.value(me, LLMP.hasFullName) or "")
    for leave in g.objects(me, P.hasSickLeave):
        start = value(leave, S.startDate)
        end = value(leave, S.endDate) or start
        if start:
            cal["away"].update(start + i * DAY for i in range((end - start).days + 1))
    for call in g.objects(me, P.hasCall):
        t = value(call, S.startDate)
        if isinstance(t, datetime):
            block(taken, t, t + timedelta(seconds=max(1, int(value(call, P.callDuration) or 1))))
    arrivals, departures = defaultdict(list), defaultdict(list)
    evidence = set()
    for visit in sorted(g.objects(me, P.hasLocationVisit)):
        t, end = value(visit, S.startDate), value(visit, S.endDate)
        if not isinstance(t, datetime):
            continue
        place = g.value(visit, P.visitedPlace)
        purpose = str(g.value(visit, P.visitPurpose))
        where = site(place)
        if purpose == "commute_arrive" and where:
            arrivals[t.date(), where].append(t)
        if purpose in ("commute_depart", "travel_depart") and where:
            departures[t.date(), where].append(t)
        about = g.value(visit, S.about)
        if (
            about
            and (me, P.hasEvent, about) in g
            and value(about, S.startDate) == t
            and value(about, S.endDate) == end
        ):
            evidence.add((about, place))
            continue
        if isinstance(end, datetime) and end > t:
            block(taken, t, end)
        elif purpose not in ("commute_arrive", "commute_return", "travel_arrive"):
            block(taken, t, t + timedelta(seconds=1))
    # A guest may join at the office only within an existing on-site interval.
    # No extra hypothetical journey is inferred from living in the same city.
    stays = defaultdict(list)
    for (d, place), times in arrivals.items():
        for t in times:
            leave = min((x for x in departures[d, place] if x > t), default=None)
            if leave:
                stays[d].append((t, leave, place))
    cal["stays"] = stays
    cal["events"] = {}
    for ev, left, right in cal["candidates"]:
        loc = g.value(ev, S.location)
        mode = str(g.value(ev, P.meetingMode))
        if (ev, S.attendee, me) not in g:
            continue
        if mode == "in_person" and ((ev, loc) not in evidence or not site(loc)):
            continue
        if mode == "virtual" and not g.value(ev, P.meetingPlatform):
            continue
        role = g.value(ev, P.underRole)
        org = g.value(role, S.worksFor) if role else None
        cal["events"][ev] = dict(
            mode=mode,
            place=str(loc) if loc else None,
            employer=str(g.value(org, S.name)) if org else None,
        )
    cal["sites"] = {}
    for _, _, place in itertools.chain.from_iterable(stays.values()):
        node = URIRef(place)
        cal["sites"][place] = (
            str(g.value(node, S.name) or ""),
            str(g.value(node, S.addressLocality) or ""),
        )


def available(cal, start, end, *, own=False):
    if start.date() in cal["away"]:
        return False
    hits = [(a, b) for a, b in cal["busy"].get(start.date(), ()) if start < b and end > a]
    # The host's existing meeting is itself in the calendar.
    return hits == [(start, end)] if own else not hits


def on_site(cal, start, end, place=None):
    return [
        where
        for a, b, where in cal["stays"].get(start.date(), ())
        if a <= start and end <= b and (not place or where == place)
    ]


def eligible_meeting(host, guest, schedules, slot, org, first, last):
    event, start, end = slot
    if not first <= start.date() <= last:
        return None
    h, g = (schedules[x["id"]] for x in (host, guest))
    meta = h["events"].get(event)
    if not meta or (meta["employer"] and meta["employer"] != org):
        return None
    if not available(h, start, end, own=True) or not available(g, start, end):
        return None
    details = dict(mode=meta["mode"], end=end.isoformat())
    if meta["mode"] == "in_person":
        place = meta["place"]
        if not on_site(h, start, end, place):
            return None
        site = h["sites"][place]
        if not all(site) or site[0] != org or host["locale"] != guest["locale"]:
            return None
        other = sorted(x for x in on_site(g, start, end) if g["sites"][x] == site)
        if not other:
            return None
        details.update(place=place, guest_workplace=other[0], locality=site[1])
    return details


def sample_count(rng, policy, kind):
    if rng.random() >= policy[kind + "_probability"]:
        return 0
    return rng.randint(*policy[kind + "_count"])


def schedule_communications(a, b, schedules, rel, seed, policy, limits):
    """Sample a time inside the relationship, respecting both calendars."""
    first, last = day(rel["first"]), day(rel["last"])
    left, right = policy["work_hours"]
    days = [
        first + DAY * i for i in range((last - first).days + 1) if (first + DAY * i).weekday() < 5
    ]
    for kind in ("email", "call"):
        r = stream(seed, kind, a["id"], b["id"], first)
        count = min(sample_count(r, policy, kind), limits.get(kind, 10**9))
        r.shuffle(days)
        for d in days:
            if not count:
                break
            duration = r.randint(*policy["call_seconds"]) if kind == "call" else 60
            slots = list(range(left * 60, right * 60 - (duration + 59) // 60 + 1, 15))
            r.shuffle(slots)
            for m in slots:
                start = datetime.combine(d, time(m // 60, m % 60))
                end = start + timedelta(seconds=duration)
                if all(available(schedules[p["id"]], start, end) for p in (a, b)):
                    for p in (a, b):
                        block(schedules[p["id"]]["busy"], start, end)
                    source, target = (a, b) if r.random() < 0.5 else (b, a)
                    uid = f"{source['uri']}/social/{target['id']}/{kind}/{start:%Y%m%dT%H%M}"
                    yield dict(
                        kind=kind,
                        record=uid,
                        sender=source["uri"],
                        recipient=target["uri"],
                        date=start.isoformat(),
                        seconds=duration,
                        employer=rel["employer"],
                        first=rel["first"],
                        last=rel["last"],
                    )
                    count -= 1
                    break


def plan_links(people, schedules, seed, cap, policy, limits=None):
    """Freeze each pair's opportunities before serialising the observed or reference graphs."""
    validate_policy(policy)
    if type(cap) != int or cap < 0:
        raise ValueError("Invalid per-host meeting cap")
    contacts, directions, selected, assigned, interactions = [], [], [], set(), []
    for a, b in itertools.combinations(sorted(people, key=lambda p: p["id"]), 2):
        if a["locale"] != b["locale"]:
            continue
        for org, first, last in sorted(set(overlaps(a, b))):
            if (
                stream(seed, "relationship", a["id"], b["id"], org, first).random()
                >= policy["relationship_probability"]
            ):
                continue
            relation = dict(
                host=a["uri"],
                guest=b["uri"],
                employer=org,
                first=first.isoformat(),
                last=last.isoformat(),
            )
            contacts.append(relation)
            for host, guest in ((a, b), (b, a)):
                r = stream(seed, "meetings", host["id"], guest["id"], org, first)
                requested = min(cap, sample_count(r, policy, "meeting"))
                taken = 0
                candidates = list(schedules[host["id"]]["candidates"])
                r.shuffle(candidates)
                for slot in candidates:
                    if taken == requested:
                        break
                    ev, start, end = slot
                    if ev in assigned:
                        continue
                    details = eligible_meeting(host, guest, schedules, slot, org, first, last)
                    if details is None or details["mode"] not in policy["modes"]:
                        continue
                    block(schedules[guest["id"]]["busy"], start, end)
                    assigned.add(ev)
                    selected.append(
                        {
                            **relation,
                            **details,
                            "host": host["uri"],
                            "guest": guest["uri"],
                            "event": str(ev),
                            "date": start.isoformat(),
                        }
                    )
                    taken += 1
                directions.append(
                    dict(
                        host=host["id"],
                        guest=guest["id"],
                        first=first.isoformat(),
                        requested=requested,
                        selected=taken,
                    )
                )
            interactions.extend(
                schedule_communications(a, b, schedules, relation, seed, policy, limits or {})
            )
    return dict(
        contacts=contacts, directions=directions, events=selected, interactions=interactions
    )


def add_visit(g, entry):
    ev, guest = URIRef(entry["event"]), URIRef(entry["guest"])
    visit = URIRef(str(guest) + "/social/visit/" + str(ev).split("/")[-1])
    g.add((guest, P.hasLocationVisit, visit))
    for pred, obj in [
        (RDF.type, P.LocationVisit),
        (S.about, ev),
        (P.visitedPlace, URIRef(entry["place"])),
        (S.startDate, Literal(datetime.fromisoformat(entry["date"]))),
        (S.endDate, Literal(datetime.fromisoformat(entry["end"]))),
        (P.visitPurpose, Literal("scheduled_activity", datatype=XSD.string)),
    ]:
        g.add((visit, pred, obj))


def project_message(g, ann, people, item):
    a, b = URIRef(item["sender"]), URIRef(item["recipient"])
    uid = URIRef(item["record"])
    start = datetime.fromisoformat(item["date"])

    def name(who):
        label = people[str(who)].get("name")
        if not label:
            raise ValueError(f"Missing observed name for {who}")
        return label

    def put(node, fields):
        for pred, obj in fields:
            g.add((node, pred, obj))
        g.add((node, P.crossPersonaLink, Literal(True)))

    if item["kind"] == "email":
        g.add((a, P.hasEmailThread, uid))
        g.add((b, P.hasEmailThread, uid))
        put(
            uid,
            [
                (RDF.type, URIRef("http://rdfs.org/sioc/ns#Thread")),
                (S.sender, a),
                (S.recipient, b),
                (P.senderName, Literal(name(a), lang="en")),
                (S.name, Literal("Work update from " + name(a), lang="en")),
                (P.emailCategory, Literal("work", datatype=XSD.string)),
                (P.messageCount, Literal(1)),
                (S.dateCreated, Literal(start)),
            ],
        )
        ann.add((uid, S.participant, a))
        ann.add((uid, S.participant, b))
    else:
        for x, y, direction in ((a, b, "outgoing"), (b, a, "incoming")):
            record = URIRef(str(uid) + "/" + direction)
            g.add((x, P.hasCall, record))
            put(
                record,
                [
                    (RDF.type, P.CallEvent),
                    (P.callWith, y),
                    (P.callDirection, Literal(direction, datatype=XSD.string)),
                    (P.callDuration, Literal(item["seconds"])),
                    (S.startDate, Literal(start)),
                    (P.contactName, Literal(name(y), datatype=XSD.string)),
                    (P.contactLayer, Literal("acquaintance", datatype=XSD.string)),
                ],
            )
            ann.add((uid, S.subjectOf, record))
            ann.add((uid, S.participant, x))
        ann.add((a, P.calledPersona, b))
    ann.add((uid, S.startDate, Literal(start)))
