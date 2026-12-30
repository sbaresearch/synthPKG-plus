"""Regression checks for the two opt-in history models, independent of pilot scores."""
from dataclasses import replace
from datetime import date, datetime, timedelta
from unittest.mock import patch

import pytest
from rdflib import Graph, RDF, URIRef

from privpkg.config.generation_config import DEFAULT_GEN_CONFIG as defaults
from privpkg.config.locale_config import get_locale
from privpkg.generator import calendar
from privpkg.generator.main import _build_narrative
from privpkg.generator.personas import PersonaFactory
from privpkg.generator.social_routines import ContactChoices, history_options
from privpkg.namespaces import PRIVPKG as SP, SCHEMA as S
from privpkg.projections import BackgroundKnowledge, build_generator_state
from privpkg.projections import calendar as agenda, commute, communication


pytestmark = pytest.mark.no_osm


def individual(days=90, routines=True, persistent=True):
    cfg = history_options(defaults, routines=routines, persistent=persistent)
    cfg = replace(cfg, timeline=dict(cfg.timeline, anchor_date="2026-01-01",
                                    persona_offset_max_days=0, window_days=days))
    with patch("privpkg.generator.personas._osm_grounded_locations", return_value=(None, None, {})):
        return PersonaFactory(seed=6253, locale_config=get_locale("US"),
                              generation_config=cfg).generate("academic_researcher")


def test_flags_are_independent():
    for a, b in ((True, False), (False, True), (True, True)):
        cfg = history_options(defaults, routines=a, persistent=b)
        assert cfg.calendar["personal_routines"] == a
        assert cfg.communication["persistent_contacts"] == b
    assert not defaults.calendar["personal_routines"]
    assert not defaults.communication["persistent_contacts"]


@pytest.mark.parametrize("days,enabled,expected", [(90, True, 12), (365, True, 49), (365, False, 12)])
def test_meeting_rate(days, enabled, expected):
    p = individual(days, enabled, False)
    nar = _build_narrative(p, None, None)
    with patch.object(calendar, "sample_lognormal_count", return_value=12), \
         patch.object(calendar, "place_events_bursty", return_value=[]) as place:
        calendar.add_work_calendar(Graph(), p, nar)
        assert place.call_args.args[1] == expected


def test_contact_roles_stability_and_followup():
    p = individual()
    pool = [dict(uri=URIRef(f"urn:person:{j}"), role="friend", tie_weight=j+1) for j in range(10)]
    forbidden = [dict(uri=URIRef("urn:doctor"), role="doctor"),
                 dict(uri=URIRef("urn:x_contact_private_0"), role="friend")]
    a, b = [ContactChoices(p, None, ch) for ch in ("call", "email")]
    assert a.choose(forbidden) is None
    a.follow_prob = 1.0
    day = date(2026, 1, 1)
    first = a.choose(pool + forbidden, day)
    assert a.choose(pool, day + timedelta(days=1)) == first
    assert first["uri"] not in a.pending
    b.choose(pool[::-1], day)
    assert a.rank == b.rank
    assert set(a.rank) == {c["uri"] for c in pool}


def test_shared_routine_times_places_and_order():
    p = individual()
    state = build_generator_state(p, _build_narrative(p, None, None), sensor_days=7)
    kb = BackgroundKnowledge(locale_config=p.locale_config, generation_config=p.generation_config)
    projs = [agenda, commute, communication]
    first = [mod.project(state, kb).observed for mod in projs]
    second = [mod.project(state, kb).observed for mod in reversed(projs)]
    assert all(set(a) == set(b) for a, b in zip(first, reversed(second)))
    cal, visits, _ = first
    assert any(r.visit for r in state.backbone.routines)
    for r in state.backbone.routines:
        assert (r.event, RDF.type, S.Event) in cal
        if r.visit:
            assert (r.visit, S.about, r.event) in visits
            assert visits.value(r.visit, SP.visitedPlace) == cal.value(r.event, S.location)
            for prop in (S.startDate, S.endDate):
                assert visits.value(r.visit, prop) == cal.value(r.event, prop)
    intervals = sorted((s.toPython(), e.toPython()) for a in cal.subjects(RDF.type, S.Event)
                       if (s := cal.value(a, S.startDate)) and (e := cal.value(a, S.endDate))
                       and isinstance(s.toPython(), datetime))
    assert all(x < y for x, y in intervals)
    assert all(prev[1] <= curr[0] for prev, curr in zip(intervals, intervals[1:]))


def test_cli_enables_both_models(monkeypatch, tmp_path):
    import sys
    from privpkg import cli
    monkeypatch.setattr(sys, "argv", ["synthpkg", "generate", "--no-llm", "--seed", "6253",
                                      "--locale", "US", "-n", "1", "-o", str(tmp_path),
                                      "--personal-routines", "--persistent-contacts"])
    with patch("privpkg.generator.personas._osm_grounded_locations", return_value=(None, None, {})), \
         patch("privpkg.generator.main.generate") as generate:
        cli.main()
        c = generate.call_args.kwargs["personas"][0].generation_config
        assert c.calendar["personal_routines"] and c.communication["persistent_contacts"]
