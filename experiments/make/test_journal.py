"""Offline regression tests. Scripted replies below exercise control flow only."""

from pathlib import Path
import sys
import csv
from datetime import date
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from journal import (
    planning,
    experiment,
    measure,
    refinement,
    external,
    analysis,
    competency,
)
from journal.common import read


def test_cq_evidence(tmp_path):
    competency.run(tmp_path)
    native = read(tmp_path / "native.json")
    assert [r["cq"] for r in native if not r["exact"]] == [7, 11, 12]
    assert all(r["exact"] for r in read(tmp_path / "augmented.json"))
    assert read(tmp_path / "summary.json")["deletions_detected"] == 12
    assert not read(tmp_path / "summary.json")["false_alarms"]
    assert not read(tmp_path / "summary.json")["temporal_errors"]
    controls = list(csv.DictReader((tmp_path / "tutorials.csv").open()))
    assert controls[2]["shape_violations"] == "0" and controls[2]["exact"] == "False"
    assert int(controls[3]["shape_violations"]) > 0 and controls[3]["exact"] == "True"


def test_planning_separation():
    p, plan = planning.setup(planning.profiles()[0], 1)
    stages = []

    def invoke(stage, prompt, data):
        assert "S_schedule" not in data
        stages.append(stage)
        if "kind" not in data:
            return dict(routine="Museum visits")
        if data["kind"] == "meeting":
            return dict(
                records=[
                    dict(
                        id="new",
                        kind="meeting",
                        text="Board meeting",
                        place="online",
                        start="2026-01-05T13:00",
                        end="2026-01-05T14:00",
                    )
                ]
            )
        if data["kind"] == "message":
            assert "new" in [x["id"] for x in data["earlier"]]
        return dict(records=[])

    rows = planning.prompted(plan, invoke)
    assert rows[-1]["id"] == "new" and len(stages) == 10
    assert not measure.links(measure.graph(plan, rows).graph(measure.OBS))["meeting_ok"]
    assert planning.profiles() == ("DE-frequent_traveler", "FR-student")


@pytest.fixture
def case():
    p, plan = planning.setup(planning.profiles()[0], 1)
    rows = [
        r
        for r in planning.rule_records(p, plan, 72001)
        if r["kind"] not in ["sensor", "health"]
    ]
    return plan, rows


def test_retrieval_and_summaries(case):
    plan, rows = case
    ds = measure.graph(plan, rows)
    groups, names = refinement.retrieve(ds, rows)
    assert names["c1"] == "Alex"
    assert sum(map(len, groups)) == len(rows)
    assert any({"review", "mreview"} <= set(x["id"] for x in group) for group in groups)
    assert any(
        {"journey", "bjourney", "pjourney"} <= set(x["id"] for x in group)
        for group in groups
    )
    assert refinement.summary(rows)["trip_count"] == 1
    assert not measure.evaluate(plan, rows, ds)["shacl"]
    assert measure.links(ds.graph(measure.OBS))["trip_ok"]
    ds.graph(measure.OBS).remove((measure.R.mreview, measure.S.about, None))
    assert not measure.links(ds.graph(measure.OBS))["meeting_ok"]


@pytest.mark.parametrize(
    "record,field,value",
    [
        ("review", "text", "Moved"),
        ("mreview", "about", "missing"),
        ("mreview", "contact", "unknown"),
        ("mreview", "about", "mreview"),
        ("mreview", "start", "2027-01-10T09:00"),
    ],
)
def test_bad_changes(case, record, field, value):
    plan, rows = case
    with pytest.raises(ValueError):
        refinement.apply(
            plan, rows, [dict(id=record, field=field, value=value)], {record}
        )


def test_edits_and_annotations(case):
    plan, rows = case

    def invoke(stage, prompt, data):
        assert "private_truth" not in str(data) and "ledger" not in data
        if stage.endswith("critic"):
            ids = [r["id"] for r in data["focus"]]
            return dict(
                reviewed=ids,
                issues=[dict(ids=["review", "mreview"], reason="Review is online")],
            )
        if stage.endswith("editor"):
            return dict(
                edits=[
                    dict(
                        id="mreview",
                        field="text",
                        value="Alex invites you to the online review.",
                    )
                ]
            )
        return dict(
            resolved=True,
            new_conflict=False,
            reason="mreview now agrees with the online meeting.",
        )

    revised, log = refinement.refine(plan, rows, invoke)
    assert log[0]["batches"][0]["accepted"]
    old, new = [measure.graph(plan, r) for r in (rows, revised)]
    for name in (measure.PRIVATE, measure.BG):
        assert set(old.graph(name)) == set(new.graph(name))
    assert set(old.graph(measure.ANN)) != set(new.graph(measure.ANN))

    def ungrounded(stage, prompt, data):
        if stage.endswith("verify"):
            return dict(resolved=True, new_conflict=False, reason="evidence")
        return invoke(stage, prompt, data)

    assert refinement.refine(plan, rows, ungrounded)[0] == rows


def test_deletion_never_a_repair():
    a = dict(
        ledger={"travel|1|2": "flag", "hours|3": "flag", "hours|4": "pass"},
        evidence=dict(shared=[], invitation=[["a", "b"]], advance=[]),
    )
    b = dict(
        ledger={"hours|3": "pass", "hours|4": "flag", "hours|5": "flag"},
        evidence=dict(shared=[], invitation=[], advance=[]),
    )
    d = measure.delta(a, b)
    assert d["repaired"] == ["hours|3"] and d["new_conflicts"] == ["hours|4"]
    assert d["lost_flags"] == ["travel|1|2"] and d["new_flags"] == ["hours|5"]
    assert d["lost_evidence"]["invitation"] == [["a", "b"]]


def test_external_query():
    e = dict(id="E01", participants=["Alex"], start="2026-03-07T10:00")
    m = [
        dict(id="M001", date="2026-03-06", contact="Alex", text="See you tomorrow!"),
        dict(
            id="M002", date="2026-03-07", contact="Alex", text="Any news?", about="E01"
        ),
    ]
    assert list(external.extract([e], m))[0]["messages"] == ["M001"]
    assert list(external.extract([e, dict(e, id="E02")], m))[0]["ambiguous"]
    assert external.mentions("March 14 and 2026-03-16", date(2026, 3, 7)) == [
        date(2026, 3, 14),
        date(2026, 3, 16),
    ]


def test_stats_and_rater_isolation(tmp_path):
    assert analysis.ordinal_alpha([(1, 1), (3, 3), (5, 5)]) == 1
    assert analysis.ordinal_alpha([(2, 2)]) is None
    tests = analysis.estimates(
        {("one", "S"): [(0.1, 0.1)] * 4, ("one", "P"): [(0.2, 0.1)] * 4}, 100, True
    )
    assert tests["S_minus_P"]["pp"] == -10 and tests["P_change"]["pp"] == -10

    def factory(root):
        def call(stage, prompt, data):
            if stage.startswith("writer"):
                return {"texts": {r["id"]: r["text"] for r in data["requested"]}}
            if stage.endswith("critic"):
                return {"reviewed": [r["id"] for r in data["focus"]], "issues": []}
            return {"records": []}

        return call

    experiment.run(tmp_path, 1, 1, factory)
    analysis.review(tmp_path)
    assert len(read(tmp_path / "private-key.json")) == 8
    for rater in "AB":
        view = (tmp_path / f"sequences-{rater}.json").read_text()
        assert "initial" not in view and "revised" not in view and "_P_" not in view
    analysis.analyse(tmp_path)
    assert read(tmp_path / "analysis.json")["inference"] is None
    with pytest.raises(ValueError):
        analysis.ratings(
            tmp_path, [tmp_path / "ratings-A.csv", tmp_path / "ratings-B.csv"]
        )


def test_monthly_ids_and_seed_isolation(tmp_path):
    key = planning.profiles()[0]
    _, plan = planning.setup(key, 12)

    def invoke(stage, prompt, data):
        if data.get("kind") == "meeting":
            return {
                "records": [
                    dict(
                        id="meet",
                        kind="meeting",
                        text="Review",
                        place="online",
                        start=data["month"] + "-08T13:00",
                        end=data["month"] + "-08T14:00",
                    )
                ]
            }
        if data.get("kind") == "message":
            event = data["earlier"][-1]
            return {
                "records": [
                    dict(
                        id="mail",
                        kind="message",
                        contact="c1",
                        about=event["id"],
                        text="See you tomorrow",
                        start=data["month"] + "-07T14:00",
                    )
                ]
            }
        return {"records": []}

    rows = planning.prompted(plan, invoke)
    index = planning.validate(rows, plan)
    assert len(rows) == 26
    for r in rows:
        if r["kind"] == "message":
            assert index[r["about"]]["start"][:7] == r["start"][:7]
    experiment.run(tmp_path, 1, 1, profile=key, seed_offset=50)
    assert read(tmp_path / "design.json")["seed_offset"] == 50
    with pytest.raises(ValueError, match="different study design"):
        experiment.run(tmp_path, 1, 1, profile=key, seed_offset=51)


def test_scenario_inputs_and_counterfactuals(tmp_path):
    import copy
    from journal.common import SRC
    from privpkg.timeline.generate import generate_dataset
    from rdflib import Graph

    scenario = read(SRC / "privpkg/timeline/demo.json")
    tests = competency.scenario_tests(
        tmp_path, scenario, Graph().parse(SRC / "ontology/shapes-timeline.ttl")
    )
    assert [t["observed_changes"] for t in tests] == ["", "7", "11", "12"]
    assert all(
        t["answers_matching_scenario"] == 12 and not t["shape_violations"]
        for t in tests
    )
    plan = read(SRC / "experiments/make/observation-plan.json")
    for group, field, value in [
        ("readings", "treatment", "degree"),
        ("journeys", "person", "nobody"),
        ("journeys", "bookingLead", 2),
        ("journeys", "amount", 0),
        ("interests", "id", "berlin"),
        ("offers", "lead", -3),
    ]:
        bad = copy.deepcopy(plan)
        bad[group][0][field] = value
        with pytest.raises(ValueError):
            generate_dataset(dict(scenario, observationPlan=bad))


def test_trip_shape_and_evidence_are_independent(case):
    from rdflib import Literal, XSD
    from journal.common import findings

    plan, rows = case
    g = measure.graph(plan, rows).graph(measure.OBS)
    p, s, trip = measure.SP, measure.S, measure.R.journey
    loc = g.value(trip, s.location)
    assert g.value(trip, p.destination).language == "en"
    assert g.value(trip, p.travelDeparture).datatype == XSD.date
    assert g.value(trip, p.travelReturn).datatype == XSD.date
    assert g.value(trip, s.startDate).datatype == XSD.dateTime
    assert not findings(g, measure.shapes())
    for pred, bad in [
        (p.destination, loc),
        (p.destination, Literal("Vienna")),
        (p.destination, Literal("Berlin", lang="en")),
        (p.travelDeparture, g.value(trip, s.startDate)),
        (p.travelReturn, g.value(trip, s.endDate)),
        (p.travelReturn, Literal("2026-01-01", datatype=XSD.date)),
        (s.location, Literal("Vienna")),
    ]:
        broken = g + type(g)()
        broken.set((trip, pred, bad))
        assert findings(broken, measure.shapes()), (pred, bad)
    # A different valid place on the booking breaks the answer's linked evidence.
    g.set((measure.R.bjourney, s.location, measure.L.Paris))
    assert not measure.links(g)["trip_ok"]


def test_literal_about_is_rejected_but_document_description_is_valid():
    from rdflib import Graph, Literal, RDF, XSD
    from journal.common import findings

    g = Graph()
    d, s = measure.D.document, measure.S
    for pred, value in [(RDF.type, s.DigitalDocument), (s.name, Literal("Notes")),
                        (s.dateModified, Literal("2026-01-01", datatype=XSD.date)),
                        (measure.SP.documentSensitivity, Literal("normal", datatype=XSD.string)),
                        (s.description, Literal("Project update", lang="en")),
                        (s.about, measure.D.project)]:
        g.add((d, pred, value))
    assert not findings(g, measure.shapes())
    g.add((d, s.about, Literal("Project update", lang="en")))
    assert findings(g, measure.shapes())
