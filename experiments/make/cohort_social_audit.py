"""Audit the recorded time and attendance evidence without using the generator's selector.

Audit both versions with the same checks. Read only observed statements and
use the plan separately to find missing or extra links. Times are local.
"""

import json
from collections import Counter, defaultdict
from datetime import datetime, date, timedelta
from pathlib import Path
import sys
import time

from rdflib import Graph, Dataset, URIRef, RDF
from rdflib.util import from_n3
from pyshacl import validate
from privpkg.namespaces import PRIVPKG as P, SCHEMA as S, NAMED_GRAPHS as NG, LLMP
from longitudinal_run import write
from cohort_generate import digest

OBS = b" " + NG["observed_pkg"].n3().encode() + b" .\n"
TERMS = {
    p.n3().encode(): p
    for p in (
        P.hasEvent,
        P.hasLocationVisit,
        P.hasEmploymentRole,
        P.hasTrip,
        P.hasCall,
        P.hasSickLeave,
        P.meetingMode,
        P.visitPurpose,
        P.visitedPlace,
        P.callDuration,
        P.travelDeparture,
        P.travelReturn,
        P.underRole,
        P.meetingPlatform,
        LLMP.hasFullName,
        S.name,
        S.startDate,
        S.endDate,
        S.location,
        S.about,
        S.addressLocality,
        S.worksFor,
        S.attendee,
    )
}
OWNER = {P.hasEvent, P.hasLocationVisit, P.hasEmploymentRole, P.hasTrip, P.hasCall, P.hasSickLeave}


def stamp(term):
    return datetime.fromisoformat(term[1:20])


def collect(folder, targets, event_ids):
    """Streaming projection of the N-Quads source restricted to audit fields."""
    plan = json.loads((folder / "plan.json").read_text())
    me = plan["uri"]
    data = defaultdict(dict)
    owned = defaultdict(set)
    captured = []
    where = defaultdict(list)
    edge_pred = (P.hasEvent.n3().encode(), P.hasLocationVisit.n3().encode())
    with (folder / "history.nq").open("rb") as f:
        for l in f:
            if not l.endswith(OBS):
                continue
            s, p, o = l[: -len(OBS)].split(b" ", 2)
            if s in targets or (p in edge_pred and o in targets):
                captured.append(l[: -len(OBS)] + b" .")
            if p not in TERMS:
                continue
            key, sub = TERMS[p], s[1:-1].decode()
            obj = o[1:-1].decode() if o.startswith(b"<") else o.decode()
            if key in OWNER:
                if sub == me:
                    owned[key].add(obj)
            elif key == S.attendee:
                if obj == me:
                    data[sub][key] = obj
            else:
                data[sub][key] = obj
    calendar = defaultdict(list)
    absent = defaultdict(set)
    jobs = []
    origins = set()
    for r in owned[P.hasEmploymentRole]:
        z = data[r]
        first = z[S.startDate][1:11]
        last = z.get(S.endDate, '"9999-12-31"')[1:11]
        jobs.append((first, last, str(from_n3(data[z[S.worksFor]][S.name])), r))

    def absence(q, start, end, why):
        for r in owned[q]:
            z = data[r]
            if start not in z:
                continue
            a = date.fromisoformat(z[start][1:11])
            b = date.fromisoformat(z.get(end, z[start])[1:11])
            while a <= b:
                absent[a.isoformat()].add(why)
                a += timedelta(days=1)

    absence(P.hasTrip, P.travelDeparture, P.travelReturn, "travel")
    absence(P.hasSickLeave, S.startDate, S.endDate, "leave")
    for pred in (P.hasEvent, P.hasCall, P.hasLocationVisit):
        for ident in sorted(owned[pred]):
            z = data[ident]
            t = z.get(S.startDate, "")
            if not t:
                continue
            if t[11] != "T":
                if pred == P.hasEvent and ("/tutorial/" in ident or "/appointment/" in ident):
                    absent[t[1:11]].add("untimed")
                continue
            left = stamp(t)
            end = z.get(S.endDate, "")
            right = stamp(end) if end and end[11] == "T" else None
            if pred == P.hasCall:
                right = left + timedelta(seconds=int(z[P.callDuration].split('"')[1]))
                kind = "call"
            elif pred == P.hasEvent:
                if not right or right <= left:
                    absent[t[1:11]].add("untimed")
                    continue
                kind = "calendar"
            else:
                purpose = z.get(P.visitPurpose, '""').split('"')[1]
                site = z.get(P.visitedPlace)
                if site:
                    where[left.date().isoformat()].append((left, site, purpose))
                if z.get(S.about) in owned[P.hasEvent]:
                    if z[S.about] in event_ids:
                        origins.add((z[S.about], site, left, right))
                        captured.extend(
                            l.encode()
                            for l in [
                                f"<{me}> {P.hasLocationVisit.n3()} <{ident}> .",
                                f"<{ident}> {RDF.type.n3()} {P.LocationVisit.n3()} .",
                                f"<{ident}> {S.about.n3()} <{z[S.about]}> .",
                            ]
                        )
                    continue
                if not right and purpose in ("commute_arrive", "commute_return", "travel_arrive"):
                    continue
                right = right or left + timedelta(seconds=1)
                kind = "journey" if purpose.endswith("_depart") else "visit"
            calendar[left.date().isoformat()].append((left, right, kind, ident))
    cases = {key: val for key, val in data.items() if key in event_ids}
    places = {
        loc: (str(from_n3(z[S.name])), str(from_n3(z[S.addressLocality])))
        for loc, z in data.items()
        if S.addressLocality in z and S.name in z
    }
    return dict(
        events=cases,
        origin=origins,
        visits=where,
        sites=places,
        agenda=calendar,
        absent=absent,
        jobs=jobs,
        person=me,
        name=str(from_n3(data[me][LLMP.hasFullName])),
        captured=captured,
    )


def check(root, people, base):
    plan = json.loads((root / "link-plan.json").read_text())
    ds = Dataset()
    ds.parse(root / "links.nq", format="nquads")
    graph = ds.graph(NG["observed_pkg"])
    ann = ds.graph(NG["benchmark_annotations"])
    focus = graph + base
    by_side = defaultdict(set)
    details = []
    issues = defaultdict(set)
    pairs = Counter()
    logs = []
    modes = Counter()
    involved = set()

    def report(key, id):
        issues[key].add(id)

    def linked(a, b, when):
        for rel in graph.objects(a, P.hasPersonalRelationship):
            if (rel, P.relContact, b) in graph and str(
                graph.value(rel, P.relationshipType)
            ) == "colleague":
                if (
                    str(graph.value(rel, S.startDate))
                    <= when
                    <= str(graph.value(rel, S.endDate) or "9999-12-31")
                ):
                    return True
        return False

    def assess(row, tag, ref, left, right, src, dst):
        d = left.date().isoformat()
        flags = set()
        for p, q in ((src, dst), (dst, src)):
            index = people[p]
            if not any(
                start <= d <= end and org == row["employer"] for start, end, org, r in index["jobs"]
            ):
                flags.add("wrong_employer_or_date")
            if not linked(URIRef(p), URIRef(q), d):
                flags.add("missing_relationship_on_date")
            flags.update(index["absent"].get(d, ()))
            for t, u, kind, other in index["agenda"].get(d, ()):
                if other != ref and left < u and right > t:
                    flags.add("overlap_" + kind)
                    side = ("guest" if p == dst else "host") if tag == "meeting" else tag
                    by_side[side].add(ref)
                    details.append(
                        dict(
                            meeting=ref,
                            side=side,
                            activity=other,
                            category=kind,
                            day=d,
                            start=left.isoformat(),
                            end=right.isoformat(),
                            other_start=t.isoformat(),
                            other_end=u.isoformat(),
                        )
                    )
            if p == dst or tag != "meeting":
                index["agenda"][d].append((left, right, "added", ref))
        for why in flags:
            report(why, ref)
        logs.append(dict(record=ref, kind=tag, problems=sorted(flags)))

    events = plan["events"]
    tags = {str(e) for e in graph.objects(None, P.hasEvent)}
    for extra in tags.symmetric_difference({r["event"] for r in events}):
        report("unexpected_or_missing_meeting", extra)
    for r in sorted(events, key=lambda e: e["date"]):
        src, dst, ref = r["host"], r["guest"], r["event"]
        host, guest, ev = map(URIRef, (src, dst, ref))
        z = people[src]["events"][ref]
        left, right = stamp(z[S.startDate]), stamp(z[S.endDate])
        d = left.date().isoformat()
        mode = str(from_n3(z[P.meetingMode]))
        modes[mode] += 1
        pairs[tuple(sorted((src, dst)))] += 1
        involved.update((src, dst))
        if not (
            z.get(S.attendee) == src
            and (host, P.hasEvent, ev) in base
            and (guest, P.hasEvent, ev) in graph
            and (ev, S.attendee, guest) in graph
            and left.isoformat() == r["date"]
            and right > left
        ):
            report("bad_attendance", ref)
        if not any(
            role == z.get(P.underRole) and org == r["employer"] and start <= d <= end
            for start, end, org, role in people[src]["jobs"]
        ):
            report("wrong_host_role", ref)
        if mode == "in_person":
            site = z[S.location]
            guest_visits = [
                v for v in graph.objects(guest, P.hasLocationVisit) if (v, S.about, ev) in graph
            ]
            actual = (ref, site, left, right) in people[src]["origin"]
            if (
                not actual
                or len(guest_visits) != 1
                or not all(
                    (v, P.visitedPlace, URIRef(site)) in graph
                    and graph.value(v, S.startDate).toPython() == left
                    and graph.value(v, S.endDate).toPython() == right
                    for v in guest_visits
                )
            ):
                report("missing_or_wrong_visit", ref)
            place = people[src]["sites"].get(site)
            for person in (src, dst):
                ix = people[person]
                day_stops = sorted(ix["visits"].get(d, ()))
                stops = [
                    (t, loc, purpose)
                    for t, loc, purpose in day_stops
                    if purpose in ("commute_arrive", "commute_depart", "travel_depart")
                    and t <= left
                ]
                if (
                    not stops
                    or stops[-1][2] != "commute_arrive"
                    or ix["sites"].get(stops[-1][1]) != place
                    or not place
                    or place[0] != r["employer"]
                ):
                    report("unverified_presence", ref)
                if not any(
                    t >= right
                    and purpose in ("commute_depart", "travel_depart")
                    and ix["sites"].get(loc) == place
                    for t, loc, purpose in day_stops
                ):
                    report("unverified_departure", ref)
        elif not z.get(P.meetingPlatform):
            report("missing_channel", ref)
        assess(r, "meeting", ref, left, right, src, dst)
    for x in plan.get("interactions", []):
        src, dst, ref = x["sender"], x["recipient"], x["record"]
        a, b, uid = map(URIRef, (src, dst, ref))
        left = datetime.fromisoformat(x["date"])
        if x["kind"] == "email":
            if not (
                (a, P.hasEmailThread, uid) in graph
                and (b, P.hasEmailThread, uid) in graph
                and (uid, S.sender, a) in graph
                and (uid, S.recipient, b) in graph
                and str(graph.value(uid, P.senderName)) == people[src]["name"]
                and graph.value(uid, S.dateCreated).toPython() == left
            ):
                report("bad_email", ref)
        else:
            for owner, other, side in ((a, b, "outgoing"), (b, a, "incoming")):
                call = URIRef(ref + "/" + side)
                if not (
                    (owner, P.hasCall, call) in graph
                    and (call, P.callWith, other) in graph
                    and str(graph.value(call, P.callDirection)) == side
                    and graph.value(call, S.startDate).toPython() == left
                    and int(graph.value(call, P.callDuration)) == x["seconds"]
                    and str(graph.value(call, P.contactName)) == people[str(other)]["name"]
                    and (uid, S.subjectOf, call) in ann
                ):
                    report("bad_call", ref)
        assess(x, x["kind"], ref, left, left + timedelta(seconds=x["seconds"]), src, dst)
    shapes = Path(__file__).resolve().parents[2] / "ontology/shapes-social.ttl"
    ok, report_graph, _ = validate(focus, shacl_graph=str(shapes), inference="none", inplace=True)
    from rdflib.namespace import SH

    errors = sorted(str(x) for x in report_graph.objects(None, SH.focusNode))
    result = dict(
        guest_conflict=len(by_side["guest"]),
        host_conflict=len(by_side["host"]),
        both_conflict=len(by_side["guest"] & by_side["host"]),
        shared_meetings=len(events),
        attending_people=len(involved),
        pairs=len(pairs),
        repeat_pairs=sum(n > 1 for n in pairs.values()),
        by_mode=dict(modes),
        communications=dict(Counter(x["kind"] for x in plan.get("interactions", []))),
        flagged_meetings=sum(1 for r in logs if r["kind"] == "meeting" and r["problems"]),
        flagged_communications=sum(1 for r in logs if r["kind"] != "meeting" and r["problems"]),
        individual_flags={k: len(v) for k, v in sorted(issues.items())},
        social_shacl_conforms=bool(ok),
        social_shacl_results=len(errors),
    )
    write(
        root / "social-audit.json",
        dict(
            summary=result,
            issues={k: sorted(v) for k, v in issues.items()},
            shacl=errors,
            items=logs,
            overlaps=details,
        ),
    )
    print(root, result, flush=True)
    return result


if __name__ == "__main__":
    start = time.perf_counter()
    a, b = map(Path, sys.argv[1:3])
    plans = [json.loads((root / "link-plan.json").read_text()) for root in (a, b)]
    event_ids = {e["event"] for plan in plans for e in plan["events"]}
    raw_ids = {f"<{t}>".encode() for t in event_ids}
    files = sorted(a.glob("long*/plan.json"))
    eligible = {
        k
        for plan in plans
        for e in plan["events"] + plan.get("contacts", [])
        for k in (e["host"], e["guest"])
    }
    people = {}
    base = Graph()
    for file in files:
        name = file.parent.name
        assert digest(file.parent / "history.nq") == digest(b / name / "history.nq")
        assert file.read_bytes() == (b / name / "plan.json").read_bytes()
        if json.loads(file.read_text())["uri"] not in eligible:
            continue
        row = collect(file.parent, raw_ids, event_ids)
        if row["captured"]:
            base.parse(data=b"\n".join(row.pop("captured")), format="nt")
        people[row["person"]] = row
    for root in (a, b):
        for p in people.values():
            p["agenda"] = defaultdict(
                list,
                {
                    d: [item for item in rows if item[2] != "added"]
                    for d, rows in p["agenda"].items()
                },
            )
        check(root, people, base)
    print("Elapsed seconds", time.perf_counter() - start)
