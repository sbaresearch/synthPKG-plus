"""Optional routine scheduling and persistent ties. All streams are local to one persona."""
from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, time, timedelta

from rdflib import Graph, Literal, RDF, URIRef, XSD

from privpkg.calendar_rules import day_hours, is_blocked, overlaps
from privpkg.generator.contacts import role_kind
from privpkg.generator.policy import emit_motivation, policy_rng, weight
from privpkg.namespaces import DATA, PRIVPKG as SP, SCHEMA as S


def history_options(config, *, routines=False, persistent=False, venues=False):
    """Opt-in calendar, contact and mobility treatments. Do not mutate the shared configuration."""
    return replace(config, calendar={**config.calendar, "personal_routines": routines, "venue_aware": venues},
                   communication={**config.communication, "persistent_contacts": persistent})


class ContactChoices:
    """Sample a stable core, occasional contacts and bounded follow-ups."""

    def __init__(self, persona, policy, channel):
        cfg = persona.generation_config.communication
        self.enabled = cfg.get("persistent_contacts", False)
        self.core_size = cfg.get("core_contacts_per_pool", 3)
        self.core_share = cfg.get("core_contact_probability", 0.4)
        self.recent_days = cfg.get("followup_days", 7)
        self.follow_prob = cfg.get("followup_probability", 0.3)
        self.seed = persona.seed
        self.rng = policy_rng(persona.seed, "ties:" + channel)
        self.attention = policy.contact_attention if policy else {}
        self.pending = {}
        self.usage = defaultdict(int)
        self.rank = {}

    def choose(self, pool, day=None):
        # The caller defines the compatible roles. Never draw private contacts
        # or use the doctor as a generic friend. Clinical contacts are anchored separately.
        eligible = [c for c in pool if "_contact_private_" not in str(c["uri"])
                    and role_kind(c["role"]) != "doctor"]
        if not eligible:
            return None
        if not self.enabled:
            return self.rng.choice(eligible)
        for c in eligible:
            u = c["uri"]
            if u not in self.rank:
                base = max(0.001, float(c.get("tie_weight", 0.01)))
                strength = base * weight(self.attention, c["role"])
                # Exponential race without replacement. Same ranking in every channel.
                self.rank[u] = (random.Random(f"{self.seed}:core:{u}").expovariate(max(strength, 1e-8)), strength)
        # Apply attention once, in the shared ranking. Reweighting every draw
        # by the same scores would give a handful of contacts nearly all slots.
        ordered = sorted(eligible, key=lambda c: self.rank[c["uri"]][0])
        core = ordered[:self.core_size]
        others = ordered[self.core_size:]
        recent = [c for c in eligible if day is not None and c["uri"] in self.pending
                  and 0 < (day - self.pending[c["uri"]]).days <= self.recent_days]
        if recent and self.rng.random() < self.follow_prob:
            contact = self.rng.choice(recent)
            del self.pending[contact["uri"]]  # no self-reinforcing reply chain
        else:
            if core and (not others or self.rng.random() < self.core_share):
                contact = self.rng.choice(core)
            else:
                # Reserve some interactions for less frequently seen contacts.
                contact = self.rng.choices(others, weights=[
                    1 / (1 + self.usage[c["uri"]]) for c in others], k=1)[0]
            if day is not None:
                self.pending[contact["uri"]] = day
        self.usage[contact["uri"]] += 1
        return contact


@dataclass(frozen=True)
class Routine:
    event: URIRef
    title: str
    start: datetime
    end: datetime
    attendee: URIRef | None = None
    visit: URIRef | None = None
    place: URIRef | None = None
    motive: URIRef | None = None


def plan_routines(persona, narrative, schedule, registry, policy, places,
                  blocked, flare_days, rest_days):
    """Schedule preferences and a subset of existing visits before projections run."""
    from privpkg.generator.lifestyle import add_location_visits

    cfg = persona.generation_config
    if not cfg.calendar.get("personal_routines"):
        return ()
    start = cfg.timeline_anchor + timedelta(days=persona.appt_offset_days)
    stop = start + timedelta(days=cfg.timeline_window)
    busy = defaultdict(list)
    for e in schedule.subjects(RDF.type, S.Event):
        s, t = schedule.value(e, S.startDate), schedule.value(e, S.endDate)
        if s and t:
            left, right = s.toPython(), t.toPython()
            if isinstance(left, datetime) and isinstance(right, datetime):
                busy[left.date()].append((left, right))
    # Reuse the visit emitter's own filters, quotas and stable identifiers. No
    # calendar projection depends on whether the commute projection ran first.
    visits = Graph()
    add_location_visits(visits, persona, narrative, blocked_ranges=blocked,
                        active_skip_dates=flare_days, rest_days=rest_days,
                        places=places, policy=policy)
    by_day = defaultdict(list)
    for v in sorted(visits.subjects(RDF.type, SP.LocationVisit), key=str):
        day = visits.value(v, S.startDate).toPython().date()
        by_day[day].append((v, str(visits.value(v, SP.visitPurpose)), visits.value(v, SP.visitedPlace)))
    people = [c for c in registry if role_kind(c["role"]) in ("family", "personal")
              and "_contact_private_" not in str(c["uri"]) and c["layer"] in ("close", "friend")]
    ties = ContactChoices(persona, policy, "routines")
    plan, used = [], set()
    gap = timedelta(minutes=cfg.calendar.get("routine_gap_minutes", 15))
    from privpkg.generator.venues import Agenda, Stop, enabled, social_place
    agenda = Agenda(persona, places).read(schedule) if enabled(persona) else None
    booked = set()

    def schedule_one(day, title, window, duration, rng, visit=None, role=None, motive=None):
        if not start <= day < stop or (day, title) in booked or is_blocked(day, blocked):
            return False
        lo, hi = window
        if persona.archetype != "retiree" and day.weekday() < 5:
            lo = max(lo, 18)
        hours = day_hours(persona.country_code, visit[1], day) if visit else None
        if hours == "closed":
            return False
        venue = None
        if agenda:
            venue = agenda.index[visit[2]] if visit else social_place(persona, places, title)
        choices = []
        for minute in range(lo*60, hi*60-duration+1, 15):
            left = datetime.combine(day, time.min) + timedelta(minutes=minute)
            right = left + timedelta(minutes=duration)
            if right.date() != day:
                continue
            if isinstance(hours, tuple) and (left.time() < hours[0] or right.time() > hours[1]):
                continue
            if (not overlaps(busy[day], left-gap, right+gap) and
                    (not agenda or agenda.fits(left, right, venue))):
                choices.append((left, right))
        # Try another compatible venue when the regular one is closed.
        if not choices and agenda and not visit and venue:
            for alternative in cfg.calendar["activity_venues"].get(title, [])[1:]:
                other = next((v for v in places if v.place_type == alternative and v.key != "home_city"), None)
                if other is None:
                    continue
                for minute in range(lo*60, hi*60-duration+1, 15):
                    left = datetime.combine(day, time.min) + timedelta(minutes=minute)
                    right = left + timedelta(minutes=duration)
                    if not overlaps(busy[day], left-gap, right+gap) and agenda.fits(left, right, other):
                        choices.append((left,right))
                if choices:
                    venue = other
                    break
        if not choices:
            return False
        left, right = rng.choice(choices)
        eligible = [c for c in people if c["role"] == role or
                    (role == "family" and role_kind(c["role"]) == "family") or
                    (role == "partner" and c["role"] == "spouse")]
        companion = None
        if role and (role == "family" or rng.random() < policy.decision.companion_share):
            companion = ties.choose(eligible, day)
        if role == "family" and not companion:
            return False
        visit_id, place = (visit[0], visit[2]) if visit else (None, None)
        if agenda:
            if venue:
                place = venue.iri
            agenda.add(Stop(left,right,venue))
        if visit_id:
            used.add(visit_id)
        busy[day].append((left, right))
        booked.add((day, title))
        event = DATA[f"{persona.id}_routine_{len(plan)}"]
        plan.append(Routine(event, title, left, right, companion["uri"] if companion else None,
                            visit_id, place, motive))
        return True

    # A model-planned activity goes through the same mobility and availability checks.
    for spec in cfg.calendar.get("planned_routines", ()):
        rng = policy_rng(persona.seed, "planned:" + spec["title"])
        anchor = datetime.fromisoformat(spec["anchor"]).date()
        initial = anchor + timedelta(days=(spec["weekday"] - anchor.weekday()) % 7)
        who = spec["companion"]
        if who == "personal":
            roles = sorted({c["role"] for c in people if role_kind(c["role"]) == "personal"})
            who = rng.choice(roles) if roles else None
        if who == "solo":
            who = None
        for offset in range(0, (stop - initial).days, spec["every_weeks"] * 7):
            day = initial + timedelta(days=offset)
            if day in (flare_days or ()):
                continue
            hour = spec["hour"]
            schedule_one(day, spec["title"], (hour, min(23, hour + 2)), spec["minutes"], rng, role=who)
    # A preference can originate from several profile facts. Allocate once
    # per activity, with a preferred weekday and occasional missed occurrences.
    intents = {}
    for it in sorted(policy.recurring_intents, key=lambda x: (-x.priority, x.key, str(x.source_iri))):
        if it.domain == "calendar" and it.event_title and it.cadence_per_week > 0:
            intents.setdefault(it.event_title, it)
    for title, it in intents.items():
        rng = policy_rng(persona.seed, "agenda:"+it.key)
        days = list(it.weekdays or range(7))
        rng.shuffle(days)
        weekly = it.cadence_per_week * policy.decision.adherence
        for offset in range(0, cfg.timeline_window, 7):
            week = start + timedelta(days=offset)
            quota = int(weekly) + int(rng.random() < weekly % 1)
            for dow in days:
                if quota <= 0:
                    break
                day = week + timedelta(days=(dow-week.weekday()) % 7)
                if (flare_days and day in flare_days) or day >= stop:
                    continue
                visit = next((v for v in by_day[day] if v[1] == it.place_type and v[0] not in used), None)
                duration = min(rng.choice((60, 75, 90)), (it.time_window[1]-it.time_window[0])*60)
                if schedule_one(day, title, it.time_window, duration, rng, visit, it.with_role, it.source_iri):
                    quota -= 1

    # Record planned leisure visits, not every errand or commute. Preserve
    # unselected visits at their original date-only precision.
    for day, candidates in sorted(by_day.items()):
        for v in candidates:
            entry = cfg.calendar.get("routine_visits", {}).get(v[1])
            if not entry or v[0] in used:
                continue
            title, probability, minutes, role = entry
            rng = policy_rng(persona.seed, "booking:"+str(v[0]))
            if rng.random() < probability:
                schedule_one(day, title, (9, 22), rng.choice(minutes), rng, v, role)
    return tuple(sorted(plan, key=lambda r: (r.start, str(r.event))))


def emit_events(graph, private, person, routines):
    for r in routines:
        graph.add((person, SP.hasEvent, r.event))
        graph.add((r.event, RDF.type, S.Event))
        graph.add((r.event, S.name, Literal(r.title, lang="en")))
        graph.add((r.event, S.attendee, person))
        graph.add((r.event, SP.eventCategory, Literal("personal", datatype=XSD.string)))
        graph.add((r.event, SP.meetingMode, Literal("in_person", datatype=XSD.string)))
        for pred, t in ((S.startDate, r.start), (S.endDate, r.end)):
            graph.add((r.event, pred, Literal(t, datatype=XSD.dateTime)))
        if r.attendee:
            graph.add((r.event, S.attendee, r.attendee))
            graph.add((r.event, SP.involvesEntity, r.attendee))
        if r.place:
            graph.add((r.event, S.location, r.place))
        if r.motive:
            emit_motivation(private, r.event, r.motive)


def time_visits(graph, routines):
    for r in routines:
        if r.visit:
            if (r.visit, SP.visitedPlace, r.place) not in graph:
                raise ValueError(f"Missing routine visit {r.visit}")
            graph.add((r.visit, S.about, r.event))
            graph.set((r.visit, S.startDate, Literal(r.start, datatype=XSD.dateTime)))
            graph.set((r.visit, S.endDate, Literal(r.end, datatype=XSD.dateTime)))
