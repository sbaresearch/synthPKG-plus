"""Common study projection, diagnostics and paired accounting."""

import hashlib
from collections import Counter
from datetime import datetime as DT
from functools import lru_cache
from itertools import combinations

from privpkg.namespaces import NAMED_GRAPHS as N
from privpkg.namespaces import PRIVPKG as SP
from privpkg.namespaces import (
    PROV,
    SOSA,
    TIME,
)
from privpkg.namespaces import SCHEMA as S
from rdflib import RDF, XSD, Dataset, Graph, Literal, Namespace, URIRef
from rdflib.namespace import FOAF

from .common import SRC, findings
from .planning import day, validate

D = Namespace("https://w3id.org/synthpkg/data/journal/")
SI = Namespace("http://rdfs.org/sioc/ns#")
CLASSES = dict(
    meeting=S.Event,
    message=SI.Thread,
    purchase=SP.Transaction,
    trip=SP.Trip,
    booking=S.Reservation,
    visit=SP.LocationVisit,
    health=S.MedicalEvent,
    sensor=SOSA.Observation,
)
OBS = N["observed_pkg"]
BG = N["background_kg"]
ANN = N["benchmark_annotations"]
PRIVATE = N["private_truth"]
R = Namespace(str(D) + "record/")
C = Namespace(str(D) + "contact/")
L = Namespace(str(D) + "place/")


@lru_cache(maxsize=1)
def shapes():
    g = Graph()
    for name in ["shapes.ttl", "shapes-venues.ttl"]:
        g.parse(SRC / "ontology" / name)
    g.parse(
        data="""@prefix sh: <http://www.w3.org/ns/shacl#> .
    @prefix s: <https://schema.org/> .
    @prefix p: <https://w3id.org/synthpkg/> .
    p:StudyInvitation a sh:NodeShape ; sh:targetClass p:Invitation ;
       sh:property [ sh:path s:about ; sh:minCount 1 ; sh:maxCount 1 ; sh:class s:Event ] .
    p:StudyTrip a sh:NodeShape ; sh:targetClass p:Trip ;
       sh:property [ sh:path s:location ; sh:minCount 1 ; sh:maxCount 1 ; sh:class s:Place ; sh:nodeKind sh:IRI ] ;
       sh:sparql [ sh:message "The destination label and trip dates must agree with the place and timestamps." ;
         sh:select '''
            PREFIX s: <https://schema.org/>
            PREFIX p: <https://w3id.org/synthpkg/>
            SELECT $this WHERE {
              $this p:destination ?label ; p:travelDeparture ?dep ; p:travelReturn ?ret .
              FILTER NOT EXISTS {
                $this s:location/s:name ?name ; s:startDate ?start ; s:endDate ?end .
                FILTER(STR(?name) = STR(?label) && SUBSTR(STR(?start),1,10) = STR(?dep)
                                               && SUBSTR(STR(?end),1,10) = STR(?ret))
              }
            }
         ''' ] .
    p:StudyReservation a sh:NodeShape ; sh:targetClass s:Reservation ;
       sh:property [ sh:path s:reservationFor ; sh:minCount 1 ; sh:maxCount 1 ; sh:class p:Trip ] .
    """,
        format="turtle",
    )
    return g


def graph(plan, rows):
    index = validate(rows, plan)
    ds = Dataset()
    g, b, a, t = [ds.graph(n) for n in (OBS, BG, ANN, PRIVATE)]
    for prefix, ns in [("synthpkg", SP), ("schema", S), ("prov", PROV)]:
        ds.bind(prefix, ns)
    g.add((D.person, RDF.type, FOAF.Person))
    for k, (name, role) in plan["contacts"].items():
        g.add((C[k], RDF.type, FOAF.Person))
        b.add((C[k], S.name, Literal(name)))
        b.add((C[k], S.description, Literal(role)))
    for k in list(plan["opening_hours"]) + ["Paris", "Vienna", "Prague", "Rome"]:
        g.add((L[k], RDF.type, S.Place))
        g.add((L[k], S.name, Literal(k)))
        b.add((L[k], S.name, Literal(k)))
    for f in plan["commitments"]:
        t.add(
            (
                D.person,
                SP.hasEvent if f["kind"] == "meeting" else SP.hasTrip,
                R[f["id"]],
            )
        )
        t.add((R[f["id"]], S.startDate, Literal(DT.fromisoformat(f["start"]))))
        t.add((R[f["id"]], S.name, Literal(f["text"])))
    for r in rows:
        kind, n = r["kind"], R[r["id"]]

        def add(pred, val):
            g.add((n, pred, val if isinstance(val, URIRef) else Literal(val)))

        add(RDF.type, CLASSES[kind])
        add(S.identifier, r["id"])
        add(S.name, r["text"])
        dt = DT.fromisoformat(r["start"])
        add(
            dict(
                message=S.dateCreated,
                purchase=S.orderDate,
                booking=S.bookingTime,
                sensor=SOSA.resultTime,
            ).get(kind, S.startDate),
            dt,
        )
        if "end" in r:
            add(S.endDate, DT.fromisoformat(r["end"]))
        if kind == "meeting":
            g.add((D.person, SP.hasEvent, n))
            if r.get("series_id"):
                from journal_v5 import series_for

                entry = series_for(plan, r)[0]
                group = D["series/" + r["series_id"]]
                add(S.superEvent, group)
                g.add((group, RDF.type, S.EventSeries))
                g.add((group, S.identifier, Literal(r["series_id"])))
                g.add((group, S.name, Literal(entry["title"])))
            add(S.attendee, D.person)
            remote = r["place"] == "online"
            g.add(
                (
                    n,
                    SP.meetingMode,
                    Literal("virtual" if remote else "in_person", datatype=XSD.string),
                )
            )
            if remote:
                g.add((n, SP.meetingPlatform, Literal("Online", datatype=XSD.string)))
            else:
                add(S.location, L[r["place"]])
            if "contact" in r:
                add(S.attendee, C[r["contact"]])
                g.add((C[r["contact"]], SP.hasEvent, n))
        if kind == "visit":
            add(SP.visitedPlace, L[r["place"]])
            add(SP.visitPurpose, r["text"])
            g.add((D.person, SP.hasLocationVisit, n))
        if kind == "message":
            add(S.sender, C[r["contact"]])
            add(S.recipient, D.person)
            if "about" in r and index[r["about"]]["kind"] == "meeting":
                add(RDF.type, SP.Invitation)
        if kind == "booking":
            add(S.location, L[r["place"]])
            add(S.underName, D.person)
        if kind == "trip":
            g.add((D.person, SP.hasTrip, n))
            add(SP.travelDeparture, dt.date())
            add(SP.travelReturn, DT.fromisoformat(r["end"]).date())
            add(SP.travelPurpose, r["text"])
            add(SP.destination, Literal(r["place"], lang="en"))
            add(S.location, L[r["place"]])
            for pred, stamp in [(TIME.hasBeginning, "start"), (TIME.hasEnd, "end")]:
                instant = URIRef(str(n) + "/" + stamp)
                add(pred, instant)
                g.add(
                    (instant, TIME.inXSDDateTime, Literal(DT.fromisoformat(r[stamp])))
                )
        if kind == "purchase":
            g.add((D.person, SP.hasTransaction, n))
            add(S.price, r["amount"])
            add(S.priceCurrency, "EUR")
            add(SP.transactionCategory, r["category"])
        if "about" in r:
            add(S.reservationFor if kind == "booking" else S.about, R[r["about"]])
        if kind == "sensor":
            add(SOSA.hasFeatureOfInterest, D.person)
            add(SOSA.hasSimpleResult, r["text"])
        # Content-addressed annotation entity. Regenerate mentions on each revision.
        doc = URIRef(
            str(n) + "/text/" + hashlib.sha256(r["text"].encode()).hexdigest()[:16]
        )
        a.add((doc, RDF.type, PROV.Entity))
        a.add((doc, PROV.wasDerivedFrom, n))
        a.add((doc, RDF.value, Literal(r["text"])))
        for k, (name, _) in plan["contacts"].items():
            import re

            if re.search(r"\b" + re.escape(name) + r"\b", r["text"], re.I):
                a.add((doc, S.mentions, C[k]))
    return ds


def links(g):
    """The two predeclared event groups, independent of how many links survive."""

    def answer(query):
        return sorted(
            [
                [str(x).removeprefix(str(R)) for x in row]
                for row in g.query(
                    query,
                    initNs={"s": S, "p": SP},
                    initBindings={"who": D.person, "other": C.c1},
                )
            ]
        )

    shared = answer("""SELECT ?event WHERE {
      ?who p:hasEvent ?event . ?other p:hasEvent ?event .
      ?event s:attendee ?who,?other ; s:startDate ?t .
      FILTER(STR(?t)='2026-01-13T10:00:00') }""")
    invite = answer("""SELECT ?event ?inv WHERE {
      ?who p:hasEvent ?event . ?event s:attendee ?other ; s:startDate ?t .
      ?inv a p:Invitation ; s:sender ?other ; s:recipient ?who ; s:about ?event .
      FILTER(STR(?t)='2026-01-13T10:00:00') }""")
    advance = answer("""SELECT ?trip ?purpose ?booking ?payment WHERE {
      ?who p:hasTrip ?trip ; p:hasTransaction ?payment .
      ?trip s:location ?dest ; s:startDate ?t ; p:travelPurpose ?purpose .
      ?booking s:reservationFor ?trip ; s:location ?dest . ?payment s:about ?trip ; s:orderDate ?d .
      FILTER(STR(?t)='2026-01-23T09:00:00' && ?d < ?t) }""")
    return dict(
        shared=shared,
        invitation=invite,
        advance=advance,
        meeting_ok=shared == [["review"]] and any(x[0] == "review" for x in invite),
        trip_ok=any(x[:2] == ["journey", "Exhibition"] for x in advance),
    )


def opportunities(rows, plan):
    ledger = {}

    def add(rule, group, flag):
        key = "|".join([rule] + sorted(x["id"] for x in group))
        ledger[key] = flag if isinstance(flag, str) else "flag" if flag else "pass"

    events = sorted(
        (x for x in rows if x["kind"] == "meeting"), key=lambda x: x["start"]
    )
    trips = [x for x in rows if x["kind"] == "trip"]
    for x, y in combinations(events, 2):
        if day(x["start"]) == day(y["start"]):
            add(
                "overlap",
                [x, y],
                "exception"
                if "online" in [x["place"], y["place"]]
                else DT.fromisoformat(x["end"]) > DT.fromisoformat(y["start"]),
            )
    physical = [x for x in events if x["place"] != "online"]
    for x in physical:
        for t in trips:
            if day(t["start"]) <= day(x["start"]) <= day(t["end"]):
                add(
                    "away",
                    [x, t],
                    DT.fromisoformat(x["start"]) < DT.fromisoformat(t["end"])
                    and DT.fromisoformat(t["start"]) < DT.fromisoformat(x["end"]),
                )
    for x, y in zip(physical, physical[1:]):
        if x["place"] == y["place"]:
            add("travel", [x, y], "exception")
            continue
        key = "-".join(sorted((x["place"], y["place"])))
        bound = plan.get("min_transfer_minutes", {}).get(key)
        add(
            "travel",
            [x, y],
            "missing"
            if bound is None
            else (
                DT.fromisoformat(y["start"]) - DT.fromisoformat(x["end"])
            ).total_seconds()
            < 60 * bound,
        )
    for r in rows:
        if r["kind"] == "visit":
            hours = plan["opening_hours"].get(r["place"])
            add(
                "hours",
                [r],
                "missing"
                if not hours
                else not hours[0] <= DT.fromisoformat(r["start"]).hour < hours[1],
            )
    return ledger


def evaluate(plan, rows, ds, conditioning=()):
    if plan.get("protocol") == 2:
        from .behaviour import assess

        return dict(
            records=Counter(r["kind"] for r in rows),
            triples=len(ds.graph(OBS)),
            shacl=findings(ds.graph(OBS), shapes()),
            evidence=links(ds.graph(OBS)),
            **assess(rows, plan, conditioning),
        )
    ledger = opportunities(rows, plan)
    check = links(ds.graph(OBS))
    counts = {
        rule: Counter(v for k, v in ledger.items() if k.startswith(rule + "|"))
        for rule in ["overlap", "away", "hours", "travel"]
    }
    return dict(
        records=Counter(r["kind"] for r in rows),
        triples=len(ds.graph(OBS)),
        shacl=findings(ds.graph(OBS), shapes()),
        evidence=check,
        rules=counts,
        ledger=ledger,
    )


def delta(a, b):
    # A missing opportunity and an unlinked record are both visible in the report.
    A, B = a["ledger"], b["ledger"]
    before = {k for k in A if A[k] in ("flag", "pass")}
    after = {k for k in B if B[k] in ("flag", "pass")}
    common = before & after
    return dict(
        repaired=sorted(k for k in common if A[k] == "flag" and B[k] == "pass"),
        new_conflicts=sorted(k for k in common if A[k] == "pass" and B[k] == "flag"),
        repair_denominator=sum(A[k] == "flag" for k in common),
        new_denominator=sum(A[k] == "pass" for k in common),
        lost=sorted(before - after),
        lost_flags=sorted(k for k in before - after if A[k] == "flag"),
        new_flags=sorted(k for k in after - before if B[k] == "flag"),
        lost_evidence={
            k: sorted(x for x in a["evidence"][k] if x not in b["evidence"][k])
            for k in ["shared", "invitation", "advance"]
        },
    )
