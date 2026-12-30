"""Integration and negative controls for dated regular histories."""

import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from longitudinal_audit import compare, in_force
from longitudinal_design import specification
from privpkg.generator.longitudinal import plan
from privpkg.namespaces import NAMED_GRAPHS as NG
from privpkg.namespaces import PRIVPKG as P
from privpkg.namespaces import SCHEMA as S
from rdflib import RDF


@pytest.fixture(scope="module")
def observed():
    p, changes = specification(2)
    h = plan(p, changes)
    datasets = []
    for count in (0, 1, 2):
        ds, _ = h.render(count)
        datasets.append(ds)
    return [ds.graph(NG["observed_pkg"]) for ds in datasets]


def test_prior_preservation_and_earlier_date_filter():
    earlier = {"a": ("2024-01-01", "1"), "b": ("2025-01-01", "2")}
    after = {"a": ("2024-01-01", "3"), "b": ("2025-01-01", "4")}
    assert compare(earlier, after, "2025-01-01")["modified"] == 1
    assert compare(earlier, {}, "2025-01-01")["lost"] == 1


def test_move_preserves_employment_and_retirement_preserves_housing(observed):
    g0, g1, g2 = observed

    def amounts(g, pred, cat, dt):
        return sorted(
            (str(g.value(n, dt)), str(g.value(n, S.price)))
            for n, c in g.subject_objects(pred)
            if str(c) == cat
        )

    def salaries(g):
        return amounts(g, P.transactionCategory, "salary", S.orderDate)

    def costs(g):
        return amounts(g, P.utilityCategory, "housing_costs", S.dateCreated)

    assert salaries(g0) == salaries(g1) and len(salaries(g0)) >= 36
    # The residence continues after retirement through the last month of 2026.
    expected_dates = [
        f"{year}-{month:02d}-01"
        for year in range(2024, 2027)
        for month in range(1, 13)
        if (year, month) >= (2024, 11)
    ]
    assert costs(g1) == costs(g2) and not costs(g0)
    assert [d for d, _ in costs(g2)] == expected_dates
    assert all(d < "2026-07-01" for d, _ in salaries(g2))
    assert len(amounts(g2, P.transactionCategory, "pension", S.orderDate)) >= 6
    assert len(list(g2.subjects(RDF.type, P.LifePhase))) == 3


def test_retirement_has_personal_activities_but_no_regular_work(observed):
    g = observed[2]
    assert not any(
        str(g.value(n, S.startDate)) >= "2026-07-01"
        for n, k in g.subject_objects(P.eventCategory)
        if str(k) == "work"
    )
    assert not any(
        str(g.value(n, S.startDate)) >= "2026-07-01"
        for n, k in g.subject_objects(P.visitPurpose)
        if str(k) == "commute_arrive"
    )
    assert any(
        str(g.value(n, S.startDate)) >= "2026-07-01"
        for n, k in g.subject_objects(P.eventCategory)
        if str(k) == "personal"
    )


def test_outdated_residence_is_detected(observed):
    g = observed[2]
    homes = sorted(
        g.subjects(RDF.type, P.HousingPhase), key=lambda n: str(g.value(n, S.startDate))
    )
    assert in_force(g, homes[0], "2024-10-31")
    assert not in_force(g, homes[0], "2024-11-01")
    assert in_force(g, homes[1], "2024-11-01")


def test_invalid_input_fails_without_emitting_activity():
    p, _ = specification(1)
    cfg = replace(
        p.generation_config, timeline=dict(p.generation_config.timeline, use_osm=True)
    )
    with pytest.raises(ValueError, match="city-level"):
        plan(replace(p, generation_config=cfg), [])


def test_return_home_between_school_and_evening_activity():
    from datetime import datetime

    from privpkg.generator.places import PlaceRef
    from privpkg.generator.venues import Stop, day_legs
    from rdflib import URIRef

    p, _ = specification(3)

    def place(kind):
        return PlaceRef(kind, URIRef("urn:" + kind), kind, kind)

    def dt(h, m=0):
        return datetime(2025, 4, 3, h, m)

    home, school, gym = (place(k) for k in ("home", "school", "gym"))
    stops = [
        Stop(dt(8), dt(8, 15), school),
        Stop(dt(9), dt(10), None),
        Stop(dt(20, 30), dt(21, 15), gym),
    ]
    legs = day_legs(p, dt(8).date(), stops, home, return_gap_minutes=120)
    assert [(a, b) for a, b, _, _ in legs] == [
        (home, school),
        (school, home),
        (home, gym),
        (gym, home),
    ]
    assert legs[1][2] == dt(8, 15) and legs[1][3] <= dt(9)
    assert all(arrive <= dt(9) or depart >= dt(10) for _, _, depart, arrive in legs)
    tight = [stops[0], Stop(dt(9, 30), dt(10), gym)]
    short = day_legs(p, dt(8).date(), tight, home, return_gap_minutes=120)
    assert short[1][:2] == (school, gym)


def test_paired_cost_check_detects_an_unrelated_change():
    from longitudinal_audit import independent_costs

    old = {
        "housing": [("2026-01-01", "rent", "690")],
        "utilities": [],
        "income": [("2026-01-25", "salary", "3000")],
    }
    new = {**old, "housing": [("2026-01-01", "rent", "980")]}
    check = independent_costs(old, new, "2026-01-01", "job_change")
    assert check["housing"]["removed"] == check["housing"]["added"] == 1
    assert independent_costs(old, new, "2026-01-01", "move")["income"]["added"] == 0
