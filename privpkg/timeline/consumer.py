"""Expose linked histories through the existing SynthPKG consumer CQs 1–5."""
from datetime import datetime, time

from rdflib import RDF, URIRef
from rdflib.namespace import SKOS

from privpkg.namespaces import BIO, LLMP, LLMPV, PRIVPKG as SP, SCHEMA as S


def _profile(h, p, owner, period):
    """Keep earlier employment roles intact. Only the snapshot uses current links."""
    if p.kind == "job":
        h.add(period, (S.roleName, p.data.get("occupation")))
    if not p.covers(h.end):
        return
    if p.kind == "residence":
        home = h.iri("assets", p.data["asset"])
        h.add(home, (RDF.type, S.Place))
        h.add(owner, (LLMP.hasHomeLocation, home))
    elif p.kind == "job":
        h.add(period, (RDF.type, BIO.Position))
        h.add(owner, (LLMP.hasCareerPosition, period),
              (LLMP.hasAffiliation, h.iri("organisations", p.data["agent"])))
        if "occupation" in p.data:
            occupation = h.iri("occupations", p.id)
            h.add(owner, (LLMP.hasOccupation, occupation))
            h.add(occupation, (RDF.type, S.Occupation), (S.name, p.data["occupation"]))


def _contacts(h, p, owner):
    roles = {"care": (("coCarer", "co-carer"), ("dependent", "dependent")),
             "hobby": (("participant", "hobby participant"),)}
    for field, role in roles.get(p.kind, ()):
        if field not in p.data:
            continue
        contact = h.iri("people", p.data[field])
        inverse = {"coCarer": "co-carer", "dependent": "carer", "participant": "hobby participant"}
        for actor, other, label, suffix in ((owner, contact, role, field),
                                            (contact, owner, inverse[field], field + "-inverse")):
            rel = h.iri("relationships", f"{p.id}/{suffix}")
            h.add(actor, (SP.hasPersonalRelationship, rel))
            h.add(rel, (RDF.type, SP.PersonalRelationship), (SP.relPerson, actor),
                  (SP.relContact, other), (SP.relationshipType, label),
                  (S.startDate, p.start), (S.endDate, p.end))
            for phase in h.graph.objects(actor, LLMP.hasLifeEvent):
                first = h.graph.value(phase, S.startDate).toPython()
                last = h.graph.value(phase, S.endDate).toPython()
                if first <= p.start <= last:
                    h.add(rel, (SP.introducedIn, phase))


def _interest(h, p, owner):
    # Membership alone says nothing about preference or strength.
    if p.kind in ("hobby", "club") and "interest" in p.data:
        pref, topic = h.iri("interests", p.id), h.iri("topics", p.id)
        h.add(owner, (LLMP.hasInterest, pref))
        h.add(pref, (RDF.type, LLMP.PreferenceStatement), (LLMP.preferencePolarity, LLMPV.likes),
              (LLMP.preferenceTarget, topic), (S.startDate, p.start), (S.endDate, p.end))
        h.add(topic, (RDF.type, SKOS.Concept), (SKOS.prefLabel, p.data["interest"]))


def _arrival(h, p, owner, commute):
    """One modelled 09:00 local arrival per sampled commute, never per workday."""
    city = p.data["workplace"]
    employer = h.data["organisations"][p.data["agent"]]
    place = h.iri("workplaces", p.id)
    h.add(place, (RDF.type, S.Place), (S.name, f"{employer} ({city})"), (S.addressLocality, city))
    day = h.graph.value(commute, S.startDate).toPython()
    visit = URIRef(f"{commute}/arrival")
    h.add(owner, (SP.hasLocationVisit, visit))
    h.add(visit, (RDF.type, SP.LocationVisit), (SP.visitedPlace, place),
          (S.startDate, datetime.combine(day, time(9))), (SP.visitPurpose, "commute_arrive"))


def project(history):
    """Add the consumer links once all periods, records and phases are present."""
    h, g = history, history.graph
    g.bind("llmpv", LLMPV)
    g.bind("skos", SKOS)
    modes = {}
    for p in h.visible:
        owner, period = h.iri("people", p.owner), h.iri("periods", p.id)
        _profile(h, p, owner, period)
        _contacts(h, p, owner)
        _interest(h, p, owner)
        if p.kind == "job" and p.covers(h.end):
            modes.setdefault(owner, set()).add(p.data.get("workMode"))
        for item in g.subjects(SP.period, period):
            for predicate in (S.attendee, S.organizer, S.sender, S.recipient):
                for entity in g.objects(item, predicate):
                    if entity != owner:
                        h.add(item, (SP.involvesEntity, entity))
            if p.kind == "job" and str(g.value(item, SP.kind)) == "commute":
                _arrival(h, p, owner, item)

    # workMode is functional. Concurrent jobs may have different arrangements.
    for owner, values in modes.items():
        if len(values) == 1:
            h.add(owner, (SP.workMode, next(iter(values))))
    for thread in g.subjects(RDF.type, SP.Invitation):
        h.add(g.value(thread, S.recipient), (SP.hasEmailThread, thread))
        h.add(thread, (SP.involvesEntity, g.value(thread, S.sender)))
