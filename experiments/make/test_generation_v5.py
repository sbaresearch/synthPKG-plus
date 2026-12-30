import random
from collections import Counter

import pytest
from journal import (
    behaviour,
    experiment,
    measure,
    planning,
    repair,
    semantic,
    setting,
    writer_audit,
)
from journal.mini import Api
from journal_v5 import clock_status, prepare, time_veto, times, title_ok
from rdflib import RDF
from travel_analysis import resample, sample_metrics, shuffled


@pytest.fixture
def plan():
    _, p = prepare(*setting.prepare(*planning.setup("FR-student", 1)))
    return dict(p, commitments=[])


def meeting(**changes):
    return dict(
        dict(
            kind="meeting",
            id="e",
            text="Design call",
            place="online",
            contact="c1",
            start="2026-01-05T10:00",
            end="2026-01-05T11:00",
        ),
        **changes,
    )


def message(t):
    return dict(
        kind="message",
        id="m",
        about="e",
        text=t,
        contact="c1",
        start="2026-01-03T08:00",
    )


@pytest.mark.parametrize(
    "text",
    [
        "10:00 to 11:00",
        "from 10:00–11:00",
        "between 10:00 and 11:00",
        "10:00 am - 11:00 am",
        "10:00 until 11:00",
    ],
)
def test_parse_ranges(text):
    assert times(text) == ("10:00", "11:00")
    assert clock_status(text, meeting()) == "pass"
    assert time_veto(text, "10:00", meeting()) is not None
    assert time_veto("Invite", "From " + text, meeting()) is None


@pytest.mark.parametrize(
    "bad",
    [
        "09:59 to 11:00",
        "10:00 to 11:01",
        "11:00–10:00",
        "10:00 (call before 11:00)",
        "10:00–11:00, lunch 12:00",
        "10:00–11:00 pm",
        "25:00",
    ],
)
def test_invalid_or_unclear_time(bad):
    assert time_veto("Invite", bad, meeting())
    assert clock_status(bad, meeting()) != "pass"


def test_title_and_range_at_generation_and_revision(plan):
    assert times("1:1 manager meeting") == ()
    good = "Invitation to Design call on 2026-01-05 from 10:00 to 11:00"
    before = [meeting(), message("Invitation to Design call")]
    after, _ = writer_audit.protect(plan, before, [meeting(text="/"), message(good)])
    assert after == [meeting(), message(good)]
    wrong, _ = writer_audit.protect(
        plan, before, [meeting(), message(good.replace("11:00", "11:01"))]
    )
    assert wrong == before
    assert semantic.grounded(
        good, good + " online", dict(meeting(), topic="Design call")
    )
    assert not semantic.grounded(
        good, good.replace("11:00", "11:01"), dict(meeting(), topic="Design call")
    )
    for title in ["/", "—", "(TBD)", "N/A", "Untitled", "..."]:
        assert not title_ok(title)
        source = [meeting(text=title), message("Invitation to clinical round")]
        new, audit = repair.guard_messages(
            plan, source, [source[0], message("Invitation to " + title)]
        )
        assert new == source and not audit[0]["published"]


def test_prompted_series_contract_and_slot_independence(plan, tmp_path):
    ss = [
        s
        for s in plan["series"]
        if s["frequency"] == "weekly" and s["title"] == "Lecture"
    ]
    assert len(ss) == 2 and ss[0]["series_id"] != ss[1]["series_id"]
    a, b = sorted(ss, key=lambda s: s["day_of_week"])
    data = dict(plan=plan, kind="meeting", earlier=[])
    shape = Api(tmp_path / "P_01").request("2026-01-meeting-0", "test", data)["text"][
        "format"
    ]["schema"]
    spec = shape["properties"]["records"]["items"]
    assert "series_id" in spec["required"]
    assert set(spec["properties"]["series_id"]["enum"]) == {
        "ad_hoc",
        *(s["series_id"] for s in plan["series"]),
    }

    def fake(stage, prompt, data):
        if stage in ("goals", "outline"):
            return {}
        if data["kind"] == "meeting":
            assert "series_id" in prompt
            return dict(
                records=[
                    meeting(series_id=a["series_id"], text="A different title"),
                    meeting(id="other", text="Lecture", series_id="ad_hoc"),
                ]
            )
        return dict(records=[])

    rows = planning.prompted(plan, fake)
    assert rows[0]["series_id"] == a["series_id"] and "series_id" not in rows[1]
    result = behaviour.assess(rows, plan)["ledger"]
    assert result["weekly_slot|e"] == "pass" and "weekly_slot|other" not in result
    assert (
        behaviour.assess([dict(rows[0], series_id=b["series_id"])], plan)["ledger"][
            "weekly_slot|e"
        ]
        == "flag"
    )
    g = measure.graph(plan, rows).graph(measure.OBS)
    group = g.value(measure.R.e, measure.S.superEvent)
    assert (group, RDF.type, measure.S.EventSeries) in g
    with pytest.raises(ValueError, match="series"):
        repair.protected(plan, rows, [dict(rows[0], series_id=b["series_id"]), rows[1]])
    for proposal in (meeting(), meeting(series_id="invented")):
        errors = []
        assert not planning.admit_records(
            [], [proposal], plan, "meeting", "2026-01", errors
        )
        assert errors


def test_native_rule_generation_keeps_source_id():
    p, plan = prepare(*setting.prepare(*planning.setup("FR-student", 1)))
    raw = planning.rule_records(p, plan, 555, coordinated=True)
    records, _ = experiment.project(raw)
    actual = measure.graph(plan, records).graph(measure.OBS)
    ids = [x for x in records if x.get("series_id")]
    assert len(ids) > 0
    assert len(list(actual.subject_objects(measure.S.superEvent))) == len(ids)


def test_statistics_keep_templates_and_people_intact():
    groups = [[(False, 1), (True, 6)], [(True, 8), (False, 2)]]
    trips = sum(groups, [])
    result = sample_metrics(trips)
    assert result["night_gap"] == 5.5 and result["abroad_gap_pp"] == 100
    sh = list(shuffled(groups, random.Random(1)))
    assert [t[0] for t in trips] == [t[0] for t in sh]
    for i, group in enumerate(groups):
        assert Counter(n for _, n in sh[2 * i : 2 * i + 2]) == Counter(
            n for _, n in group
        )
    sample = list(resample([[groups[0], []], [groups[1]]], random.Random(7)))
    assert sample[-2:] == groups[1]
    assert len(sample) in (2, 4, 6)
    assert sample_metrics([(True, 1)]) is None
