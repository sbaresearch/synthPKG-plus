"""Optional dated study, treatment and vehicle records in template-based histories.

The input defines periods and a cadence. Occurrences are date-only records,
not time-slotted meetings. Existing measurements stay independent of treatment.
"""
from datetime import date, timedelta

from rdflib import Literal, RDF, URIRef

from privpkg.namespaces import DATA, LLMP, PRIVPKG as P, SCHEMA as S
from privpkg.projections.periods import agent, period


def _dates(g, person, first, last, every, reserved):
    away = [(g.value(t, P.travelDeparture).toPython(), g.value(t, P.travelReturn).toPython())
            for t in g.objects(DATA[person.id], P.hasTrip)
            if g.value(t, P.travelDeparture) and g.value(t, P.travelReturn)]
    holidays = set().union(*(person.locale_config.get_holidays(year)
                             for year in range(first.year, last.year + 1)))
    start = first
    while start <= last:
        for i in range(min(every, (last - start).days + 1)):
            day = start + timedelta(days=i)
            if day.weekday() < 5 and day not in holidays and day not in reserved and not any(
                    a <= day <= b for a, b in away):
                reserved.add(day)
                yield day
                break
        if every > (last - start).days:
            break
        start += timedelta(days=every)


def project(g, person, periods):
    me = DATA[person.id]
    reserved = set()
    for entry in periods:
        first, last = (date.fromisoformat(entry[key]) for key in ("start", "end"))
        kind, key = entry["kind"], "extra_" + entry["id"]
        if kind == "vehicle":
            asset = DATA[f"{person.id}_{key}_car"]
            ownership = period(g, person, key, P.Ownership, "ownership", first, last)
            g.add((asset, RDF.type, S.Car))
            g.add((asset, S.name, Literal(entry["name"])))
            g.add((ownership, P.asset, asset))
            if entry["use_for_commute"]:
                for leg in g.subjects(P.kind, Literal("commute")):
                    if (leg, S.attendee, me) in g and first <= g.value(leg, S.startDate).toPython() <= last:
                        g.add((leg, P.usesVehicle, ownership))
                        g.add((leg, P.mode, Literal("car")))
            continue

        study = kind == "study"
        node = period(g, person, key, P.EducationPhase if study else P.TreatmentPeriod,
                      kind, first, last, entry["name"])
        provider = agent(g, node, entry["provider"])
        if study:
            g.add((me, LLMP.hasEducationTrainingEvent, node))
            g.add((node, P.educationLevel, Literal(entry["level"])))
            g.add((node, S.provider, Literal(entry["provider"])))
        label = "tutorial" if study else "appointment"
        for day in _dates(g, person, first, last, entry["interval_days"], reserved):
            event = URIRef(f"{node}/{label}/{day}")
            invite = URIRef(f"{event}/invitation")
            sent = max(first, day - timedelta(days=entry["notice_days"]))
            g.add((me, P.hasEvent, event))
            g.add((event, RDF.type, S.Event))
            g.add((event, RDF.type, P.Activity))
            g.add((event, P.kind, Literal(label)))
            g.add((event, S.name, Literal(f"{label.title()} · {entry['name']}")))
            g.add((event, S.startDate, Literal(day)))
            g.add((event, S.attendee, me))
            g.add((event, S.organizer, provider))
            g.add((event, P.period, node))
            if study:
                g.add((event, RDF.type, P.RequiredTutorial))
                g.add((event, P.duringStudy, node))
            g.add((me, P.hasEmailThread, invite))
            g.add((invite, RDF.type, URIRef("http://rdfs.org/sioc/ns#Thread")))
            g.add((invite, RDF.type, P.Invitation))
            g.add((invite, P.emailCategory, Literal("education" if study else "health")))
            g.add((invite, P.messageCount, Literal(1)))
            g.add((invite, S.about, event))
            g.add((invite, S.sender, provider))
            g.add((invite, S.recipient, me))
            g.add((invite, S.dateCreated, Literal(sent)))
            g.add((invite, S.name, Literal(f"Invitation · {entry['name']}")))
