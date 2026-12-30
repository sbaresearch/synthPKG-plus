"""Plan meetings, activity venues and visits using the same dated commitments."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from math import asin, cos, radians, sin, sqrt, ceil
from random import Random
import re

from rdflib import Literal, RDF, URIRef, XSD
from privpkg.calendar_rules import day_hours, commutes_to_workplace, is_workday, is_blocked
from privpkg.generator.places import PlaceRef
from privpkg.namespaces import DATA, PRIVPKG as SP, SCHEMA as S


def enabled(p):
    return p.generation_config.calendar.get("venue_aware", False)


def provider_name(p, study):
    return study.institution or f"{p.city} Study Centre"


def extend_places(p, places, plan):
    """Keep the original routine list untouched: new venues do not imply extra random errands."""
    if not enabled(p):
        return places
    result = list(places)
    def add(key, name, kind, suffix=None):
        result.append(PlaceRef(key, DATA[f"{p.id}_{suffix or 'place_'+key}"], name, kind))

    add("residence", "Home", "home", "place_home_departure")
    if p.archetype == "student":
        for i, phase in enumerate(plan.education_phases):
            key = "campus" if not i else f"campus_{i}"
            add(key, provider_name(p, phase) + " campus", "university")
    existing = {v.place_type for v in result}
    # These are fictional local venues. Do not invent an address or claim OSM coordinates.
    for kind, label in p.generation_config.calendar["fallback_venues"].items():
        if kind not in existing:
            add("agenda_"+kind, label.format(city=p.home_city or p.city), kind)
    return tuple(result)


def campus_key(i):
    return "campus" if i == 0 else f"campus_{i}"


def campus(places, i=0):
    return next((v for v in places if v.key == campus_key(i)), None)


def social_place(p, places, title):
    # A regular activity has a stable venue. A previously planned visit takes precedence.
    choices = p.generation_config.calendar["activity_venues"].get(title, [])
    for kind in choices:
        matches = [v for v in places if v.place_type == kind and v.key != "home_city"]
        if matches:
            return Random(f"{p.seed}:venue:{title}").choice(matches)
    return None


def meeting_place(p, places, title, category, virtual, day, plan):
    if virtual:
        return None
    if category == "work" and p.archetype == "student":
        for i, phase in enumerate(plan.education_phases if plan else ()):
            if phase.start_date <= day and (phase.end_date is None or day < phase.end_date):
                return campus(places, i)
        return None
    if category == "work":
        if re.search(r"\b(client (meeting|visit)|site visit|on.site consultation)\b", title, re.I):
            return next((v for v in places if v.place_type == "client_site"), None)
        return next((v for v in places if v.key == "workplace"), None)
    return social_place(p, places, title)


def open_at(p, venue, start, end):
    if not venue:
        return True
    hours = day_hours(p.country_code, venue.place_type, start.date())
    if hours is None:
        bounds = p.generation_config.calendar["venue_hours"].get(venue.place_type)
        if bounds:
            hours = tuple(time.fromisoformat(x) for x in bounds)
    return hours != "closed" and (not isinstance(hours, tuple) or
        (start.time() >= hours[0] and end.time() <= hours[1] and start.date() == end.date()))


def transfer(p, a, b):
    """Estimated minimum time between sites. No routing or inferred coordinates."""
    if a.iri == b.iri:
        return timedelta()
    cfg = p.generation_config.calendar["transfers"]
    kinds = {a.place_type, b.place_type}
    # In a dated scenario the child's local school is in the home town.
    local_commute = (p.generation_config.timeline.get("journey_minutes")
                     and kinds & {"home", "school"} and kinds & {"workplace", "university"})
    if (kinds == {"home", "workplace"} or local_commute) and (p.commute_duration_s or 0) > 0:
        n = ceil(p.commute_duration_s/60)
    elif all(x is not None for x in (a.lat, a.lon, b.lat, b.lon)):
        la, lb = radians(a.lat), radians(b.lat)
        h = sin((lb-la)/2)**2 + cos(la)*cos(lb)*sin(radians(a.lon-b.lon)/2)**2
        km = 12742 * asin(min(1, sqrt(h)))
        n = ceil(km * cfg["detour"] * 60 / cfg["speed_kmh"]) + cfg["access_minutes"]
    else:
        n = cfg["commute_minutes"] if kinds & {"workplace","university","client_site"} else cfg["local_minutes"]
    return timedelta(minutes=n)


@dataclass(frozen=True)
class Stop:
    start: datetime
    end: datetime
    place: PlaceRef | None
    event: URIRef | None = None
    existing_visit: URIRef | None = None


def day_legs(p, day, stops, home, *, return_gap_minutes=None):
    """Allocate uninterrupted travel outside calendar commitments, including video calls."""
    ordered = sorted(stops, key=lambda x: (x.start, x.end))
    if any(x.end > y.start for x, y in zip(ordered, ordered[1:])):
        return None
    first = datetime.combine(day, time.min)
    until = first + timedelta(days=1)
    free, legs = [], []
    at, t = home, first
    for dest in ordered + [Stop(until, until, home)]:
        if t < dest.start:
            free.append((t, dest.start))
        if dest.place:
            # A brief stop (e.g. a school drop-off) need not be the point of
            # departure hours later. Go home if both journeys fit around calls
            # and there is enough time at home to justify the extra travel.
            if (return_gap_minutes and at.place_type not in {"home", "workplace", "university", "client_site"}
                    and dest.place != home and free):
                back = transfer(p, at, home)
                out = transfer(p, home, dest.place)
                early = next((l for l, r in free if r-l >= back), None)
                late = next((max(l, r-out-timedelta(minutes=10)) for l, r in reversed(free)
                             if r-l >= out), None)
                if early is not None and late is not None and late-early-back >= timedelta(minutes=return_gap_minutes):
                    legs.append((at, home, early, early+back))
                    legs.append((home, dest.place, late, late+out))
                    at, t, free = dest.place, dest.end, []
                    continue
            duration = transfer(p, at, dest.place)
            if duration:
                # Leave after the last remote call that fits, or travel before that call.
                gaps = [g for g in free if g[1] - g[0] >= duration]
                if not gaps:
                    return None
                if dest.start == until:
                    dep = gaps[0][0]
                else:
                    l, r = gaps[-1]
                    dep = max(l, r-duration-timedelta(minutes=10))
                legs.append((at, dest.place, dep, dep+duration))
            at = dest.place
            free = []
        t = dest.end
    return legs


def travel_purposes(src, dst):
    """Client visits occupy work time, but only the regular workplace or campus is a commute destination."""
    usual = {"workplace", "university"}
    to_site = dst.place_type in usual
    back = src.place_type in usual and dst.key == "residence"
    leave = "commute_depart" if to_site or (src.place_type in usual and dst.place_type != "client_site") else "travel_depart"
    arrive = "commute_arrive" if to_site else ("commute_return" if back else "travel_arrive")
    return leave, arrive


class Agenda:
    def __init__(self, p, places):
        self.p = p
        self.days = defaultdict(list)
        self.index = {v.iri: v for v in places}
        self.home = next(v for v in places if v.key == "residence")

    def fits(self, start, end, place):
        if start.date() != end.date() or not open_at(self.p, place, start, end):
            return False
        proposed = self.days[start.date()] + [Stop(start, end, place)]
        return day_legs(self.p, start.date(), proposed, self.home) is not None

    def add(self, stop):
        self.days[stop.start.date()].append(stop)

    def read(self, graph):
        for event in graph.subjects(RDF.type, S.Event):
            a, b = graph.value(event,S.startDate), graph.value(event,S.endDate)
            if a and b and isinstance(a.toPython(),datetime) and isinstance(b.toPython(),datetime):
                self.add(Stop(a.toPython(), b.toPython(), self.index.get(graph.value(event,S.location)), event))
        return self


def make_stops(p, places, graph, routines):
    if not enabled(p):
        return ()
    agenda = Agenda(p,places).read(graph)
    for r in routines:
        agenda.add(Stop(r.start,r.end,agenda.index.get(r.place),r.event,r.visit))
    return tuple(sorted((s for rows in agenda.days.values() for s in rows), key=lambda s:(s.start, str(s.event))))


def emit_mobility(g, p, places, stops, blocked=(), excluded=()):
    """Emit the dated visits and journeys from the same plan used by the calendar."""
    agenda = Agenda(p, places)
    for stop in stops:
        agenda.add(stop)
    def name(v):
        g.add((v.iri, RDF.type, S.Place))
        g.add((v.iri, S.name, Literal(v.name,lang="en")))
        g.add((v.iri, SP.placeType, Literal(v.place_type,datatype=XSD.string)))
        if v.place_type in {"school", "paediatrics"} and v.key.startswith("agenda_"):
            g.add((v.iri, S.addressLocality, Literal(p.home_city or p.city, lang="en")))

    def visit(identifier, venue, start, purpose):
        name(venue)
        v = DATA[f"{p.id}_agenda_{identifier}"]
        g.add((DATA[p.id], SP.hasLocationVisit, v))
        g.add((v,RDF.type,SP.LocationVisit))
        g.add((v,SP.visitedPlace,venue.iri))
        g.add((v,S.startDate,Literal(start, datatype=XSD.dateTime)))
        g.add((v,SP.visitPurpose,Literal(purpose,datatype=XSD.string)))
        return v

    main = {"workplace","university","client_site"}
    # An evening class or social outing must not suppress a regular daytime
    # commute. Include an optional work/study block if no other activity
    # requires attendance at the primary site that day.
    site = next((v for v in places if v.key in {"campus", "workplace"}), None)
    if site and commutes_to_workplace(p):
        cfg = p.generation_config
        rate = cfg.archetypes.get(p.archetype, {}).get("commute_attendance", 0.5)
        for day, rows in list(agenda.days.items()):
            if (not is_workday(p.country_code, day) or day in excluded or
                    is_blocked(day, blocked) or any(r.place and r.place.place_type in main for r in rows)):
                continue
            if Random(f"{p.seed}:daytime:{day}").random() >= rate:
                continue
            left, right = (datetime.combine(day, time.fromisoformat(t))
                           for t in cfg.calendar["ordinary_day"])
            if agenda.fits(left, right, site):
                agenda.add(Stop(left,right,site))

    for day, entries in sorted(agenda.days.items()):
        for stop in entries:
            if not stop.place:
                continue
            name(stop.place)
            if stop.existing_visit or stop.event is None:
                continue
            # Keep the clinical sensitivity metadata from add_appointment_visits.
            if stop.place.place_type == "clinic":
                continue
            key = str(stop.event).rsplit("/",1)[-1]
            v = visit(key, stop.place, stop.start, "scheduled_activity")
            g.add((v,S.endDate,Literal(stop.end,datatype=XSD.dateTime)))
            g.add((v,S.about,stop.event))
        legs = day_legs(p, day, entries, agenda.home,
                        return_gap_minutes=p.generation_config.calendar.get("return_gap_minutes"))
        if legs is None:
            raise ValueError(f"No feasible journey for {p.id} on {day}")
        for i,(src,dst,dep,arr) in enumerate(legs):
            stem = f"{day}_{i}"
            leave, arrive = travel_purposes(src, dst)
            v = visit(stem+"_out",src,dep,leave)
            w = visit(stem+"_in",dst,arr,arrive)
            g.add((v,S.endDate,Literal(arr,datatype=XSD.dateTime)))
            g.add((v,SP.arrivalVisit,w))
    return set(agenda.days)
