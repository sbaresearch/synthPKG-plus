"""Small controlled calendar examples for the same entry point as ordinary generation."""

from datetime import datetime, date, timedelta
from types import SimpleNamespace
import json
from pathlib import Path
import pytest
from pyshacl import validate
from rdflib import ConjunctiveGraph, Literal, RDF, XSD
from privpkg.generator.social_graph import wire_social_graph
from privpkg.generator.social_temporal import load_policy, validate_policy
from privpkg.namespaces import (
    LLMP,
    NAMED_GRAPHS as NG,
    PRIVPKG as P,
    SCHEMA as S,
    persona_namespace,
)

DATA = persona_namespace("AT_remote_employee")
FIRST = date(2025, 1, 1)
START = datetime(2025, 1, 8, 11)
END = START + timedelta(hours=1)
SHAPES = Path(__file__).resolve().parents[2] / "ontology/shapes-social.ttl"


def example(issue="", *, onsite=False, probability=1):
    cg = ConjunctiveGraph()
    g = cg.get_context(NG["observed_pkg"])
    people = []
    for n in ("a", "b"):
        p = SimpleNamespace(
            id=n,
            name=n,
            archetype="remote_employee",
            city="Linz",
            country_code="AT",
            employer="University",
            appt_offset_days=0,
            generation_config=SimpleNamespace(timeline_anchor=FIRST, timeline_window=31),
        )
        people.append(p)
        me, role, phase, place = (
            DATA[n],
            DATA[n + "_employment_1"],
            DATA[n + "_phase_1"],
            DATA[n + "_work"],
        )
        g.add((me, LLMP.hasLifeEvent, phase))
        g.add((phase, RDF.type, P.LifePhase))
        g.add((phase, S.startDate, Literal(FIRST)))
        g.add((me, P.hasEmploymentRole, role))
        g.add((role, S.startDate, Literal(FIRST)))
        g.add((role, S.worksFor, DATA.org))
        g.add(
            (
                DATA.org,
                S.name,
                Literal("Previous Employer" if issue == "placeholder" else "University"),
            )
        )
        g.add((place, P.placeType, Literal("workplace")))
        g.add((place, S.name, Literal("University")))
        g.add(
            (place, S.addressLocality, Literal("Wels" if n == "b" and issue == "city" else "Linz"))
        )
        for purpose, hour in [("commute_arrive", 9), ("commute_depart", 16)]:
            v = DATA[n + purpose]
            if n == "b" and issue == "absent":
                continue
            g.add((me, P.hasLocationVisit, v))
            g.add((v, S.startDate, Literal(START.replace(hour=hour))))
            g.add((v, P.visitedPlace, place))
            g.add((v, P.visitPurpose, Literal(purpose)))
    if issue in {"job_change", "last_day"}:
        g.add(
            (
                DATA.b_employment_1,
                S.endDate,
                Literal(START.date() - timedelta(days=int(issue == "job_change"))),
            )
        )
    if issue in {"conflict", "back_to_back", "host_busy"}:
        who = DATA.a if issue == "host_busy" else DATA.b
        g.add((who, P.hasEvent, DATA.blocker))
        g.add((DATA.blocker, S.startDate, Literal(START - timedelta(hours=1))))
        g.add(
            (
                DATA.blocker,
                S.endDate,
                Literal(START + timedelta(minutes=0 if issue == "back_to_back" else 1)),
            )
        )
    if issue in {"travel", "leave"}:
        pred, left, right = (
            (P.hasTrip, P.travelDeparture, P.travelReturn)
            if issue == "travel"
            else (P.hasSickLeave, S.startDate, S.endDate)
        )
        g.add((DATA.b, pred, DATA.absence))
        for t in (left, right):
            g.add((DATA.absence, t, Literal(START.date())))
    if issue == "call":
        g.add((DATA.b, P.hasCall, DATA.call))
        g.add((DATA.call, S.startDate, Literal(START)))
        g.add((DATA.call, P.callDuration, Literal(60)))
    e = DATA.event
    g.add((DATA.a, P.hasEvent, e))
    for k, v in [
        (S.startDate, Literal(START)),
        (S.endDate, Literal(END)),
        (RDF.type, S.Event),
        (S.attendee, DATA.a),
        (P.underRole, DATA.a_employment_1),
        (P.eventCategory, Literal("work")),
        (P.meetingMode, Literal("in_person" if onsite else "virtual", datatype=XSD.string)),
    ]:
        g.add((e, k, v))
    if onsite:
        g.add((e, S.location, DATA.a_work))
        g.add((DATA.a, P.hasLocationVisit, DATA.visit))
        for k, v in [
            (RDF.type, P.LocationVisit),
            (S.startDate, Literal(START)),
            (S.endDate, Literal(END)),
            (S.about, e),
            (P.visitedPlace, DATA.a_work),
        ]:
            g.add((DATA.visit, k, v))
    elif issue != "missing_channel":
        g.add((e, P.meetingPlatform, Literal("Zoom")))
    rules = {
        **load_policy(),
        "relationship_probability": probability,
        "meeting_probability": 1,
        "email_probability": 0,
        "call_probability": 0,
    }
    plan = wire_social_graph(
        cg,
        people,
        {"colleague_meal_count": 0, "colleague_colocation_count": 0, "mutual_contact_prob": 0},
        seed=125,
        policy=rules,
    )
    return g, cg.get_context(NG["benchmark_annotations"]), plan


@pytest.mark.parametrize(
    "reason",
    [
        "job_change",
        "travel",
        "leave",
        "conflict",
        "host_busy",
        "call",
        "missing_channel",
        "placeholder",
    ],
)
def test_blocked_meeting(reason):
    assert not example(reason)[2]["events"]


@pytest.mark.parametrize("reason", ["city", "absent"])
def test_no_unsupported_physical_visit(reason):
    assert not example(reason, onsite=True)[2]["events"]


@pytest.mark.parametrize("reason", ["back_to_back", "last_day"])
def test_boundary_is_inclusive_for_employment_and_exclusive_for_meeting_end(reason):
    assert len(example(reason)[2]["events"]) == 1


def test_reference_and_negative_controls():
    g, ann, plan = example(onsite=True)
    assert len(plan["events"]) == 1
    assert len(list(g.subjects(S.about, DATA.event))) == 2
    node = next(ann.subjects(P.goldAnswer, None))
    answer = json.loads(str(ann.value(node, P.goldAnswer)))
    query = str(ann.value(node, P.sparqlQuery))
    assert [list(map(str, row)) for row in g.query(query)] == answer
    assert not list(g.triples((None, P.goldAnswer, None)))
    assert validate(g, shacl_graph=str(SHAPES))[0]
    visit = next(v for v in g.subjects(S.about, DATA.event) if v != DATA.visit)
    g.remove((visit, S.about, DATA.event))
    assert not validate(g, shacl_graph=str(SHAPES))[0]
    g.add((visit, S.about, DATA.event))
    g.remove((DATA.b, P.hasEvent, DATA.event))
    assert not validate(g, shacl_graph=str(SHAPES))[0]
    assert not list(g.query(query))


def test_sampling_is_reproducible_and_optional():
    assert example()[2] == example()[2]
    g, ann, plan = example(probability=0)
    assert not plan["contacts"] and not plan["events"] and not plan["interactions"]
    assert not list(ann.subjects(P.goldAnswer, None))
    with pytest.raises(ValueError):
        validate_policy({**load_policy(), "relationship_probability": 1.1})
    with pytest.raises(ValueError):
        validate_policy({**load_policy(), "meeting_count": [3, 1]})
