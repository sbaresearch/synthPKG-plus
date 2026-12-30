"""Dated contexts for the regular domain generators.

Plan a continuous observation window for each set of circumstances. Use only
records belonging to that context on the record date. This preserves the random
streams on either side of a transition, including in the no-change comparison.
Build once per context, then reuse the projections for matched comparisons.
"""

from __future__ import annotations

import hashlib
import json
import random
from collections import Counter
from dataclasses import dataclass, replace
from datetime import date, timedelta
from pathlib import Path

from faker import Faker
from rdflib import RDF, XSD, Dataset, Literal, URIRef

from privpkg.generator.background import add_background_knowledge
from privpkg.generator.contacts import (
    _add_contact_node,
    _emit_personal_relationship,
    role_kind,
)
from privpkg.generator.finance import monthly_income
from privpkg.generator.iri import org_iri
from privpkg.generator.main import _build_narrative
from privpkg.generator.mentions import build_aliases
from privpkg.generator.phases import HousingPhaseData, _infer_career_level
from privpkg.namespaces import (
    BIO,
    DATA,
    LLMP,
    PROV,
    persona_scope,
)
from privpkg.namespaces import NAMED_GRAPHS as NG
from privpkg.namespaces import PRIVPKG as P
from privpkg.namespaces import SCHEMA as S
from privpkg.projections import PROJECTIONS, BackgroundKnowledge, build_generator_state
from privpkg.projections.periods import period

DAY = timedelta(days=1)
DYNAMIC = ("calendar", "work", "finance", "commute", "lifestyle", "communication")
SHARED = ("health", "contacts", "sensors", "travel", "family_care", "hobbies", "clubs")
DATES = (S.startDate, S.orderDate, S.dateCreated, S.dateModified, P.refillDate)


def as_day(value):
    return date.fromisoformat(str(value)[:10])


def _change(p, kind, v):
    cfg = p.generation_config
    if kind == "move":
        if v["home"] == p.home_city or v["minutes"] <= 0:
            raise ValueError("Specify a different home and positive journey time")
        cfg = replace(
            cfg,
            timeline=dict(
                cfg.timeline, housing_tenure=v["tenure"], journey_minutes=v["minutes"]
            ),
        )
        return replace(
            p,
            home_city=v["home"],
            generation_config=cfg,
            commute_duration_s=v["minutes"] * 60,
            street_address="",
            commute_pattern="local" if v["home"] == p.city else "suburban",
        )
    if kind == "retire" and p.employer:
        return replace(
            p,
            archetype="retiree",
            work_mode="remote",
            employer="",
            employer_type="none",
            job_title="Retired",
            income_tier=v["tier"],
            confidential_project=None,
        )
    if (
        kind in {"job_change", "start_job"}
        and v["employer"]
        and v["employer"] != p.employer
    ):
        if bool(p.employer) != (kind == "job_change"):
            raise ValueError("Incompatible preceding job")
        return replace(
            p,
            archetype=v.get("template", p.archetype),
            employer=v["employer"],
            job_title=v["job_title"],
            employer_type=v.get("sector", p.employer_type),
            work_mode=v["mode"],
            income_tier=v["tier"],
            confidential_project=None,
        )
    raise ValueError(f"Unsupported transition {kind}")


def _colleagues(p, original, index):
    # Personal contacts persist. Draw a new team for a new job. These are
    # colleagues, not every person the employee has ever known.
    keep = [dict(c) for c in original if role_kind(c["role"]) != "work"]
    if not p.employer:
        return keep, []
    fake = Faker(p.locale)
    fake.seed_instance(f"team-{p.seed}-{index}")
    new = []
    rng = random.Random(f"roles-{p.seed}-{index}")
    for j in range(max(4, len(original) - len(keep))):
        suffix = f"team{index}_{j}"
        name = fake.name()
        role = "supervisor" if j == 0 else "colleague"
        new.append(
            dict(
                uri=DATA[f"{p.id}_contact_{suffix}"],
                name=name,
                role=role,
                org=p.employer,
                aliases=build_aliases(name),
                suffix=suffix,
                layer="friend" if j < 3 else "acquaintance",
                tie_weight=round(rng.uniform(0.02, 0.12), 3),
            )
        )
    return keep + new, new


@dataclass
class Context:
    state: object
    emitted: dict
    start: date
    kind: str
    home: int
    occupation: int
    new_team: list
    dates: dict
    sites: dict

    @property
    def persona(self):
        return self.state.persona


def _index(outputs, p, home, job):
    dates, sites = {}, {}
    for part in outputs.values():
        for g in (part.observed, part.private):
            for predicate in DATES:
                for n, value in g.subject_objects(predicate):
                    dates.setdefault(n, as_day(value))
            for n in g.subjects(RDF.type, S.Place):
                if "_location_workplace" in str(n) or "_place_campus" in str(n):
                    sites[n] = URIRef(f"{n}_job{job}")
                elif "_location_clinic" not in str(n):
                    sites[n] = URIRef(f"{n}_home{home}")
    sites[DATA[f"{p.id}_project_0"]] = DATA[f"{p.id}_project_job{job}"]
    return dates, sites


def plan(persona, changes, *, calendars=None, story=None):
    """Build the native projections, optionally with dated calendar proposals per context.

    Each proposal set also covers the period after the next transition so
    the same state can be rendered as a matched no-transition control.
    """
    if calendars is not None:
        starts = {str(persona.generation_config.timeline_anchor), *(str(x[0]) for x in changes)}
        if set(calendars) != starts:
            raise ValueError("A calendar is required for every supplied context")
    cfg = persona.generation_config
    if persona.appt_offset_days or cfg.timeline.get("use_osm", True):
        raise ValueError(
            "Use a zero-offset profile and city-level locations for dated generation"
        )
    start = cfg.timeline_anchor
    end = start + DAY * cfg.timeline_window
    if not cfg.calendar.get("venue_aware"):
        raise ValueError("Dated generation requires the venue-aware calendar")
    p = persona
    with persona_scope(persona):
        contexts = []
        home = job = 0
        for d, kind, v in [(start, "initial", {}), *changes]:
            if contexts and not contexts[-1].start < d <= end:
                raise ValueError(
                    "Transitions must be strictly ordered inside the window"
                )
            team, registry = [], None
            if contexts:
                p = _change(p, kind, v)
                if kind == "move":
                    home += 1
                    registry = contexts[-1].state.registry
                else:
                    job += 1
                    registry, team = _colleagues(p, contexts[0].state.registry, job)
            settings = p.generation_config
            if calendars is not None:
                settings = replace(settings, calendar=dict(
                    settings.calendar, planned_agenda=calendars[str(d)]))
            if kind in {"initial", "move"}:
                settings = replace(
                    settings,
                    timeline=dict(
                        settings.timeline,
                        housing_tier=p.income_tier,
                        housing_income=monthly_income(p),
                    ),
                )
            p = replace(
                p,
                generation_config=replace(
                    settings,
                    calendar=dict(
                        settings.calendar,
                        remote_only=bool(p.employer and p.work_mode == "remote"),
                    ),
                ),
            )
            n = _build_narrative(p, None, Path("."))
            # The input defines the job changes. Never sample a second one
            # independently inside the salary or narrative generator.
            n = replace(
                n, life_events=[e for e in n.life_events if e["type"] != "job_change"]
            )
            if contexts:
                initial = contexts[0].state.narrative
                n = replace(
                    n,
                    life_events=initial.life_events,
                    routine_locations=initial.routine_locations,
                    fitness_activities=initial.fitness_activities,
                    entertainment_preferences=initial.entertainment_preferences,
                    private_relationships=initial.private_relationships,
                    wearable_profile=initial.wearable_profile,
                    health_doc=initial.health_doc,
                )
            # Optional phase narrative from the planner. Keep the same identity and dated facts.
            if story is not None:
                p, n = story(p, n, d)
            state = build_generator_state(
                p,
                n,
                sensor_days=cfg.timeline_window + 1,
                active_contacts=registry,
                shared_travel=contexts[0].state.backbone if contexts else None,
            )
            kb = BackgroundKnowledge(p.locale_config, p.generation_config)
            emitted = {k: PROJECTIONS[k](state, kb) for k in DYNAMIC}
            dates, sites = _index(emitted, p, home, job)
            contexts.append(
                Context(state, emitted, d, kind, home, job, team, dates, sites)
            )
        return History(persona, contexts, end)


def _drop(g, node):
    g.remove((node, None, None))
    g.remove((None, None, node))


def _advance_notices(contexts):
    """Keep advance notices already issued for an unchanged future charge.

    The payment must resolve uniquely by its financial facts in the later
    phase. A coincidentally reused local identifier is insufficient.
    """
    retained = [dict() for _ in contexts]
    aliases = [dict() for _ in contexts]
    fields = (S.orderDate, S.name, S.price, S.priceCurrency, P.transactionCategory)
    for i, current in enumerate(contexts[:-1]):
        mail = current.emitted["communication"].observed
        original = current.emitted["finance"].observed
        stop = contexts[i + 1].start
        for notice, target in mail.subject_objects(S.about):
            sent, due = current.dates.get(notice), current.dates.get(target)
            if not (sent and due and current.start <= sent < stop <= due):
                continue
            facts = tuple(original.value(target, k) for k in fields)
            if None in facts:
                continue
            j = max(h for h, ctx in enumerate(contexts) if ctx.start <= due)
            later = contexts[j].emitted["finance"].observed
            def matches(graph):
                return {n for n in graph.subjects(S.orderDate, facts[0])
                        if all((n, k, v) in graph for k, v in zip(fields, facts))}
            candidates = matches(later)
            if len(candidates) != 1 or matches(original) != {target}:
                continue
            new = candidates.pop()
            stable = aliases[j].setdefault(new, URIRef(f"{target}_from_{current.start}"))
            retained[i][notice] = (target, stable)
    return retained, aliases


class History:
    def __init__(self, p, contexts, end):
        self.p, self.contexts, self.end = p, contexts, end
        self.person = DATA[p.id]
        self.kb = BackgroundKnowledge(p.locale_config, p.generation_config)
        self.shared = {k: PROJECTIONS[k](contexts[0].state, self.kb) for k in SHARED}
        self.core = PROJECTIONS["core"](contexts[0].state, self.kb)

    def render(self, steps=None, *, choice_catalog=None):
        """Generate a full graph, or retain only the first 'steps' changes."""
        if steps is None:
            steps = len(self.contexts) - 1
        if not 0 <= steps < len(self.contexts):
            raise ValueError("Invalid change count")
        with persona_scope(self.p):
            ds = Dataset()
            g, t, a = [
                ds.graph(NG[n])
                for n in ("observed_pkg", "private_truth", "benchmark_annotations")
            ]
            add_background_knowledge(ds.graph(NG["background_kg"]))
            stats = Counter()
            for k, output in self.shared.items():
                g += output.observed
                t += output.private
                a += output.annotations
                stats[k] = len(output.observed)
            contexts = self.contexts[: steps + 1]
            self._profile(g, t, a, contexts)
            self._periods(g, t, contexts)
            notices, aliases = _advance_notices(contexts)
            for i, c in enumerate(contexts):
                stop = (
                    contexts[i + 1].start if i + 1 < len(contexts) else self.end + DAY
                )
                self._records(
                    g, t, a, c, stop, stats, is_current=(i == len(contexts) - 1),
                    notices=notices[i], aliases=aliases[i]
                )
            self._links(g, contexts)
            if periods := self.p.generation_config.timeline.get("dated_periods"):
                from privpkg.projections.dated_periods import project
                project(g, self.p, periods)
            if choice_catalog is not None:
                from privpkg.generator.record_choices import project as select_details
                select_details(g, t, self.p, choice_catalog)
            from privpkg.generator.call_schedule import coordinate
            for key, value in coordinate(g, self.person, self.p.generation_config.communication).items():
                stats["calls_" + key] = value
            return ds, dict(stats)

    def _profile(self, g, t, a, contexts):
        # Base identity, interests and private household facts last across jobs.
        p, me = self.p, self.person
        current = contexts[-1].persona
        g += self.core.observed
        t += self.core.private
        for graph in (g, t):
            for link in (
                LLMP.hasAffiliation,
                LLMP.hasCareerPosition,
                P.workMode,
                P.archetype,
                P.lifeStage,
                P.careerLevel,
            ):
                graph.remove((me, link, None))
            graph.add((me, P.archetype, Literal(current.archetype)))
            graph.set(
                (
                    DATA[f"{p.id}_occupation"],
                    S.name,
                    Literal(current.job_title, lang="en"),
                )
            )
            if current.employer:
                graph.add((me, LLMP.hasAffiliation, org_iri(current.employer)))
                graph.add((me, P.workMode, Literal(current.work_mode)))
            # Remove the default undated employer pointer. Never collapse
            # different organisations to the truncated legacy slug.
            for org in set(graph.subjects(S.name, Literal(p.employer, lang="en"))):
                if (org, RDF.type, S.Organization) in graph and org != org_iri(
                    p.employer
                ):
                    _drop(graph, org)
        for node in list(g.objects(me, P.hasEmploymentRole)):
            _drop(g, node)
        phase = DATA[f"{p.id}_phase_1"]
        g.remove((phase, None, None))
        g.add(
            (
                me,
                P.lifeStage,
                Literal(
                    contexts[-1].state.backbone.life_plan.life_stage,
                    datatype=XSD.string,
                ),
            )
        )
        if current.archetype != "retiree":
            g.add(
                (
                    me,
                    P.careerLevel,
                    Literal(_infer_career_level(current), datatype=XSD.string),
                )
            )
        for c in contexts:
            if c.kind == "retire":
                for leave in list(t.subjects(RDF.type, P.SickLeave)):
                    if as_day(t.value(leave, S.startDate)) >= c.start:
                        _drop(t, leave)
                    elif as_day(t.value(leave, S.endDate)) >= c.start:
                        t.set((leave, S.endDate, Literal(c.start - DAY)))
        # Retain generation provenance, not undated QA answers about the initial profile.
        act = DATA[f"{p.id}_generation_activity"]
        spec = json.dumps(
            [
                (
                    str(c.start),
                    c.kind,
                    c.persona.employer,
                    c.persona.job_title,
                    c.persona.archetype,
                    c.persona.home_city,
                    c.persona.work_mode,
                    c.persona.income_tier,
                    c.state.params["config_hash"],
                )
                for c in contexts
            ]
        )
        for _, pred, obj in self.core.annotations.triples((act, None, None)):
            if not str(pred).endswith("wasConfiguredBy") and pred != P.configHash:
                a.add((act, pred, obj))
        a.add(
            (
                act,
                P.configHash,
                Literal(
                    hashlib.sha256(spec.encode()).hexdigest()[:16], datatype=XSD.string
                ),
            )
        )
        for name in (
            "observed_pkg",
            "private_truth",
            "benchmark_annotations",
            "background_kg",
        ):
            a.add((NG[name], RDF.type, PROV.Entity))
            a.add((NG[name], PROV.wasGeneratedBy, act))

    def _periods(self, g, t, contexts):
        me, p = self.person, self.p
        base = contexts[0].state
        homes = [c for c in contexts if c.kind in ("initial", "move")]
        jobs = [c for c in contexts if c.kind != "move"]
        plan = base.backbone.life_plan
        housing = [
            HousingPhaseData(
                c.persona.home_city,
                c.persona.generation_config.timeline["housing_tenure"],
                c.start,
                homes[j + 1].start - DAY if j + 1 < len(homes) else None,
            )
            for j, c in enumerate(homes)
        ]
        studies = list(plan.education_phases)
        if p.archetype == "student" and len(jobs) > 1:
            studies = [replace(e, end_date=jobs[1].start - DAY) for e in studies]
        plan = replace(plan, housing_phases=housing, education_phases=studies)
        dated = replace(base, backbone=replace(base.backbone, life_plan=plan))
        for name in ("housing", "asset_ownership", "education"):
            for n, pred, o in PROJECTIONS[name](dated, self.kb).observed:
                g.add((n, pred, contexts[0].sites.get(o, o)))
        roles = []
        for j, c in enumerate(jobs):
            last = jobs[j + 1].start - DAY if j + 1 < len(jobs) else None
            q = c.persona
            if q.archetype == "student":
                role = DATA[f"{p.id}_edu_0"]
            elif q.archetype == "retiree":
                role = period(
                    g, p, "retirement", P.RetirementPeriod, "retirement", c.start, last
                )
                fund = DATA[f"{p.id}_pension_provider"]
                g.add((role, P.agent, fund))
                g.add((fund, RDF.type, S.Organization))
                g.add((fund, S.name, Literal("Pension provider")))
            else:
                role = period(
                    g, p, f"employment_{j + 1}", S.EmployeeRole, "job", c.start, last
                )
                org = org_iri(q.employer)
                for pred, obj in [
                    (S.worksFor, org),
                    (P.agent, org),
                    (S.employee, me),
                    (P.roleWorkMode, Literal(q.work_mode)),
                    (P.workplace, Literal(q.city)),
                    (S.roleName, Literal(q.job_title, lang="en")),
                    (S.location, c.sites[DATA[f"{p.id}_location_workplace"]]),
                ]:
                    g.add((role, pred, obj))
                g.add((me, P.hasEmploymentRole, role))
                g.add((org, RDF.type, S.Organization))
                g.add((org, S.name, Literal(q.employer, lang="en")))
                if not last:
                    g.add((role, RDF.type, BIO.Position))
                    for graph in (g, t):
                        graph.add((me, LLMP.hasCareerPosition, role))
            roles.append(role)
        self.roles = roles
        for i, c in enumerate(contexts):
            ph = DATA[f"{p.id}_phase_{i + 1}"]
            home, role = DATA[f"{p.id}_housing_{c.home}"], roles[c.occupation]
            g.add((me, LLMP.hasLifeEvent, ph))
            g.add((ph, RDF.type, P.LifePhase))
            g.add((ph, P.phaseOrdinal, Literal(i + 1)))
            g.add((ph, P.phaseType, Literal(c.kind, datatype=XSD.string)))
            g.add((ph, S.startDate, Literal(c.start)))
            g.add(
                (
                    ph,
                    S.endDate,
                    Literal(
                        contexts[i + 1].start - DAY
                        if i + 1 < len(contexts)
                        else self.end
                    ),
                )
            )
            g.add((ph, P.sourcePeriod, home))
            g.add((ph, P.sourcePeriod, role))
            if c.kind != "move":
                g.add((role, P.introducedIn, ph))
            if not i:
                continue
            point = DATA[f"{p.id}_transition_{i}"]
            t.add((me, P.hasPrivateLifeEvent, point))
            for pred, obj in [
                (RDF.type, P.Transition),
                (RDF.type, P.LifeEvent),
                (P.lifeEventDate, Literal(c.start)),
                (
                    P.lifeEventType,
                    Literal(
                        "relocation" if c.kind == "move" else c.kind,
                        datatype=XSD.string,
                    ),
                ),
                (P.kind, Literal(c.kind)),
                (P.affectedPeriod, home if c.kind == "move" else role),
            ]:
                t.add((point, pred, obj))
            if c.kind != "move":
                for contact in contexts[i - 1].state.registry:
                    if role_kind(contact["role"]) == "work":
                        for rel in list(g.subjects(P.relContact, contact["uri"])):
                            g.set((rel, S.endDate, Literal(c.start - DAY)))
                for z in c.new_team:
                    _add_contact_node(
                        g,
                        me,
                        p.id,
                        z["suffix"],
                        z["name"],
                        z["role"],
                        z["org"],
                        z["layer"],
                        random.Random(p.seed),
                        str(z["tie_weight"]),
                    )
                    _emit_personal_relationship(
                        g,
                        me,
                        z["uri"],
                        p.id,
                        z["suffix"],
                        z["role"],
                        z["layer"],
                        ph,
                        c.start,
                    )

    def _records(self, g, t, a, c, stop, stats, is_current, notices, aliases):
        """Project full dated bundles. Keep child identifiers unique across plans.

        References inherit their target's identifier, not the date of the
        referring record. Never silently attach mail to a reused local index.
        """
        p, me = self.p, self.person
        active = {n for n, d in c.dates.items() if c.start <= d < stop}
        # Select a linked thread with its source even if the notification
        # crosses a boundary. Keep the actual creation date on the thread.
        mail = c.emitted["communication"].observed
        for n, target in mail.subject_objects(S.about):
            if target not in c.dates:
                continue
            if target in active and n not in active:
                active.add(n)
                stats["boundary_threads_retained"] += 1
            elif target not in active and n not in notices:
                active.discard(n)
        names = {n: URIRef(f"{n}_from_{c.start}") for n in active}
        names.update(aliases)
        stats["boundary_threads_retained"] += len(notices)
        names.update(c.sites)
        for part in c.emitted.values():
            for n, source in part.annotations.subject_objects(P.mentionSource):
                if source in active:
                    names[n] = URIRef(f"{n}_from_{c.start}")
        for key, part in c.emitted.items():
            for source, output in zip(part, (g, t, a)):
                inactive_mentions = {
                    n
                    for n, target in source.subject_objects(P.mentionSource)
                    if target not in active
                }
                for s, pred, o in source:
                    if s in inactive_mentions:
                        continue
                    # Preserve the person's existing care providers after a
                    # change of address. Their clinics do not move with them.
                    if c.home and "_location_clinic" in str(s):
                        continue
                    if s in notices and pred == S.about and o == notices[s][0]:
                        output.add((names[s], pred, notices[s][1]))
                        continue
                    if (
                        s in c.dates
                        and s not in active
                        or o in c.dates
                        and o not in active
                    ):
                        continue
                    if (
                        s == me
                        and pred
                        in (
                            LLMP.hasHomeLocation,
                            S.workLocation,
                            S.memberOf,
                            P.hasSalaryIncome,
                        )
                        and not is_current
                    ):
                        continue
                    if s == DATA[f"{p.id}_salary_fact"] and not is_current:
                        continue
                    if s == DATA[f"{p.id}_location_home"] and not is_current:
                        continue
                    # City-level scenarios have no address or route coordinates.
                    if pred in (
                        S.geo,
                        S.latitude,
                        S.longitude,
                        S.streetAddress,
                        S.postalCode,
                    ):
                        continue
                    if (s, RDF.type, S.GeoCoordinates) in source:
                        continue
                    if (
                        s == DATA[f"{p.id}_location_home"]
                        and pred == S.addressLocality
                        and not str(o)
                    ):
                        continue
                    if s == me and pred == P.hasEvent and o not in active:
                        continue
                    subj, obj = names.get(s, s), names.get(o, o)
                    output.add((subj, pred, obj))
                    if output is g:
                        stats[key] += 1
        # A home remains the same place across employment changes. The generic
        # departure site supplied by the travel generator needs its locality.
        dwelling = DATA[f"{p.id}_dwelling_{c.home}"]
        home = DATA[f"{p.id}_place_home_departure"]
        if home in names:
            g.set(
                (
                    names[home],
                    S.addressLocality,
                    Literal(c.persona.home_city, lang="en"),
                )
            )
            g.add((dwelling, S.location, names[home]))

    def _links(self, g, contexts):
        def at(day):
            return next(c for c in reversed(contexts) if c.start <= day)

        for n, cat in list(g.subject_objects(P.eventCategory)):
            if str(cat) not in ("education", "work"):
                continue
            c = at(as_day(g.value(n, S.startDate)))
            role = self.roles[c.occupation]
            if str(cat) == "work" and not c.persona.employer:
                raise ValueError(f"Work without employment: {n}")
            g.add((n, P.duringStudy if str(cat) == "education" else P.underRole, role))
        for n, cat in list(g.subject_objects(P.transactionCategory)):
            if str(cat) not in ("salary", "pension", "scholarship"):
                continue
            c = at(as_day(g.value(n, S.orderDate)))
            role = self.roles[c.occupation]
            payer = g.value(role, P.agent)
            if not payer:
                raise ValueError(f"No payer for {role}")
            g.add((n, RDF.type, P.Payment))
            g.add((n, P.kind, Literal(str(cat))))
            g.add((n, P.period, role))
            g.add((n, S.recipient, self.person))
            g.add((n, S.sender, payer))
        for n in list(g.subjects(RDF.type, P.UtilityBill)):
            c = at(as_day(g.value(n, S.dateCreated)))
            g.add((n, S.about, DATA[f"{self.p.id}_dwelling_{c.home}"]))
        # An arrival visit is evidence for an actual commute. Keep the time
        # on the visit and the calendar date on the derived activity.
        for visit, purpose in list(g.subject_objects(P.visitPurpose)):
            if str(purpose) != "commute_arrive":
                continue
            d = as_day(g.value(visit, S.startDate))
            c = at(d)
            node = URIRef(f"{visit}_journey")
            g.add((node, RDF.type, P.Activity))
            g.add((node, RDF.type, S.Event))
            g.add((node, P.kind, Literal("commute")))
            g.add((node, S.attendee, self.person))
            g.add((node, S.startDate, Literal(d)))
            g.add(
                (
                    node,
                    S.name,
                    Literal(
                        "Commute to campus"
                        if c.persona.archetype == "student"
                        else "Commute to work",
                        lang="en",
                    ),
                )
            )
            g.add((node, S.location, g.value(visit, P.visitedPlace)))
            g.add((node, S.subjectOf, visit))
            g.add((node, P.atHome, DATA[f"{self.p.id}_housing_{c.home}"]))
            g.add((node, P.period, self.roles[c.occupation]))
            g.add((self.person, P.hasEvent, node))
