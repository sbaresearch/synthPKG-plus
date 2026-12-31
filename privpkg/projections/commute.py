"""Commute projection: home/work/clinic locations, OSRM route, visits.

This is the "commute" projection; the underlying emitters
live in privpkg/generator/locations.py and lifestyle.py.
"""
from __future__ import annotations

from rdflib import Graph

from privpkg.generator.lifestyle import add_appointment_visits, add_commute_pattern, add_location_visits
from privpkg.generator.locations import add_locations

from .state import BackgroundKnowledge, GeneratorState, ProjectionResult, pin_ambient_rng


#: Backbone fields this projection reads. tests/test_declared_reads.py hands it only these,
#: and generator/instantiation.py derives BACKBONE_CONSUMERS from them.
READS = ('appointments', 'blocked_ranges', 'holidays', 'immobile_flare_dates', 'in_person_meetings', 'places', 'policy', 'routines', 'scheduled_stops', 'visit_rest_days')


def project(state: GeneratorState, kb: BackgroundKnowledge) -> ProjectionResult:
    pin_ambient_rng(state.seed)
    p = state.persona
    obs, priv, ann = Graph(), Graph(), Graph()
    add_locations(priv, p, state.narrative, include_private_home=True)
    add_locations(obs, p, state.narrative, include_private_home=False)
    blocked = list(state.backbone.blocked_ranges)
    flares = state.backbone.immobile_flare_dates or frozenset()
    add_location_visits(obs, p, state.narrative, blocked_ranges=blocked,
                        active_skip_dates=flares,
                        rest_days=state.backbone.visit_rest_days,
                        places=state.backbone.places,
                        policy=state.backbone.policy, priv=priv)
    from privpkg.generator.social_routines import time_visits
    time_visits(obs, state.backbone.routines)
    from privpkg.generator.venues import emit_mobility, campus
    planned = state.backbone.scheduled_stops
    routed_days = (emit_mobility(obs, p, state.backbone.places, planned, blocked,
                                 flares | state.backbone.holidays) if planned else set())
    add_appointment_visits(obs, p, state.backbone.appointments, planned)
    meetings: dict = {}
    for start, end in state.backbone.in_person_meetings:
        meetings.setdefault(start.date(), []).append((start, end))
    add_commute_pattern(obs, p, state.narrative,
                        holidays=state.backbone.holidays,
                        blocked_ranges=blocked,
                        meetings=meetings, routed_days=routed_days, campus=campus(state.backbone.places),
                        active_skip_dates=flares)
    return ProjectionResult(obs, priv, ann)
