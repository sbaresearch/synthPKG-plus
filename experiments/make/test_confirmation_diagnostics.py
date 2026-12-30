import csv
from collections import Counter
from pathlib import Path

import pytest
from confirmation_diagnostics import (
    check_time,
    index,
    location_cue,
    range_matches,
    series_audit,
    transitions,
)

WEEK = {
    "series": [
        {"title": "Lecture", "frequency": "weekly", "day_of_week": i, "hour": 10}
        for i in [0, 2]
    ]
    + [{"title": "Review", "frequency": "monthly", "day_of_month": 1, "hour": 10}]
}


def meeting(title, day=5):
    return {
        "id": "e",
        "kind": "meeting",
        "text": title,
        "start": f"2026-01-{day:02}T10:00",
        "end": f"2026-01-{day:02}T11:00",
    }


def test_slots_keep_dates_and_do_not_recruit_by_later_title():
    draft = [meeting("Class", 6)]
    change = next(iter(series_audit(WEEK, draft, [meeting("Lecture", 6)])))
    assert (change["fixed"], change["dynamic"]) == ("absent", "flag")
    change = next(
        iter(series_audit(WEEK, [meeting("Lecture", 7)], [meeting("Course", 7)]))
    )
    assert (change["fixed"], change["dynamic"]) == ("pass", "absent")
    assert not list(series_audit(WEEK, [meeting("Review")], [meeting("Review")]))


def test_time_change_still_visible_for_frozen_membership():
    change = next(
        iter(series_audit(WEEK, [meeting("Lecture")], [meeting("Course", 6)]))
    )
    assert change["fixed"] == "flag"
    assert (
        check_time(dict(meeting("Lecture"), start="2026-01-05T10:15"), {(0, 10, 0)})
        == "flag"
    )


def test_repeated_and_missing_ids_fail():
    with pytest.raises(ValueError):
        index([meeting("A"), meeting("B")])
    with pytest.raises(ValueError):
        list(series_audit(WEEK, [meeting("Lecture")], []))


def test_unassessable_and_disappearing_checks_are_distinct():
    changes = list(
        transitions(
            {"day|a": "flag", "day|b": "flag", "day|c": "flag"},
            {"day|a": "missing", "day|c": "pass"},
        )
    )
    assert changes == [
        ("day", "a", "flag", "missing"),
        ("day", "b", "flag", "absent"),
        ("day", "c", "flag", "pass"),
    ]


def test_two_clock_readings_need_the_right_day_and_both_endpoints():
    e = meeting("Lecture")
    assert range_matches("5 January 2026 from 10:00 to 11:00", e)
    assert not range_matches("2026-01-06 from 10:00 to 11:00", e)
    assert not range_matches("2026-01-05 from 10:00 to 11:15", e)
    assert not range_matches("2026-01-05 10:00", e)
    assert not range_matches("2026-01-05 from 10:00 to 11:00 pm", e)


def test_location_omission_is_distinct_from_corrected_venue():
    assert location_cue("Online with Léa", "client") == "remote_cue"
    assert location_cue("Client review with Léa", "client") == "unresolved"
    assert location_cue("Meeting at the client", "client") == "venue_cue"


def test_annotations_cover_exact_frozen_texts_once():
    root = Path(__file__).parent

    def keys(p):
        with p.open(newline="") as stream:
            return Counter(
                tuple(r[k] for k in ("arm", "history", "id", "before", "after"))
                for r in csv.DictReader(stream)
            )

    a = keys(root / "revision_codes.csv")
    assert a == keys(root / "results/confirmation12/report/changes.csv")
    assert set(a.values()) == {1}
