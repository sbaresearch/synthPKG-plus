from dataclasses import replace
from datetime import date, timedelta

import conditional_travel as study
import pytest
from conditional_analysis import cell
from privpkg.generator import travel


@pytest.fixture(scope="module")
def austrian():
    return study.roster("AT")[0]


def test_cohort_calibration_and_default(austrian):
    assert not austrian.generation_config.realism.get("conditional_travel")
    assert [v["n"] for v in study.fit().values()] == [81, 37]
    original = travel.get_travel_date_ranges(austrian, None)
    assert [(s.isoformat(), e.isoformat()) for s, e in original] == [
        (x["start"], x["end"])
        for x in study.rows(study.AT / "trips.csv")
        if x["persona"] == austrian.id
    ]


def test_duration_scope_and_distance(austrian):
    for purpose in ["conference", "work", "medical", "business"]:
        assert (
            travel.conditional_nights(
                austrian, dict(city="Barcelona", purpose=purpose), 4
            )
            == 4
        )
    assert travel.conditional_nights(austrian, dict(city="Barcelona"), 0) == 0
    assert travel.conditional_nights(austrian, dict(city="Unknown location"), 4) == 4
    assert travel.conditional_nights(austrian, dict(city="Barcelona"), 4) == 6
    assert travel.conditional_nights(austrian, dict(city="Graz"), 3) == 2
    assert travel.travel_exposure(5, 1000, "leisure") > travel.travel_exposure(
        5, 100, "leisure"
    )
    assert travel.travel_exposure(5, 100, "leisure") > travel.travel_exposure(
        5, 100, "family"
    )


@pytest.mark.parametrize("weights", [{"family": 9.0}, {"conference": 9.0}, None])
def test_order_matches_delivered_destination(austrian, weights):
    cfg = austrian.generation_config
    person = replace(
        austrian,
        generation_config=replace(
            cfg, realism=dict(cfg.realism, conditional_travel=True)
        ),
    )
    original = travel.get_travel_date_ranges(austrian, None, weights)
    dates = travel.get_travel_date_ranges(person, None, weights)
    slots = travel.trip_slots(person, None, dates, weights)
    plan = travel.trip_plan(person, weights)
    assert len(slots) == len(original) == len(plan)
    for (s, e), slot in zip(original, slots, strict=True):
        dest = dict(city=slot.dest_label.split(",")[0], purpose=slot.purpose)
        assert s == slot.start
        assert (slot.end - s).days == travel.conditional_nights(
            person, dest, (e - s).days
        )


def test_medical_and_window_limits(monkeypatch, austrian):
    first = date(2025, 9, 1)
    last = first + timedelta(days=12)
    med = (first + timedelta(days=4), first + timedelta(days=5))
    spans = [(first, first + timedelta(days=2)), (last - timedelta(days=2), last), med]
    monkeypatch.setattr(travel, "medical_trip", lambda p: dict(nights=1))
    monkeypatch.setattr(travel, "conditional_nights", lambda *a: 20)
    revised = travel._condition_stays(austrian, spans, last, None)
    assert revised == [(first, med[0] - timedelta(days=1)), spans[1], med]


def test_eurostat_orientation():
    data = dict(
        id=["duration", "purpose", "c_dest", "time", "freq", "geo", "unit"],
        size=[2, 2, 2, 1, 1, 1, 1],
        source="ESTAT",
        value={"5": 42},
    )
    data["dimension"] = {
        k: {"category": {"index": {v: i for i, v in enumerate(vals)}}}
        for k, vals in zip(
            data["id"],
            [
                ["N_GE1", "N_GE4"],
                ["PER", "TOTAL"],
                ["DOM", "FOR"],
                ["2025"],
                ["A"],
                ["DE"],
                ["NR"],
            ],
            strict=True,
        )
    }
    assert cell(data, "DE", "FOR", "N_GE4") == 42
    data["status"] = {"5": "u"}
    with pytest.raises(ValueError):
        cell(data, "DE", "FOR", "N_GE4")
