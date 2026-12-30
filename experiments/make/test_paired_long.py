"""Offline checks for longitudinal branching, protected events and linked updates."""

import pytest
from rdflib import Graph, Literal, URIRef
from rdflib.namespace import XSD

from paired_long.activity import apply
from paired_long.base import P, S, ctx_for
from paired_long.finish import replace_body
from paired_long.review import groups


def example():
    env = dict(
        contexts=[
            dict(
                start=d,
                employer=e,
                registry=dict(
                    c1=dict(type="work", uri="urn:old", name="Eva First"),
                    c2=dict(type="work", uri="urn:new", name="Emma Next"),
                ),
            )
            for d, e in [("2024-01-01", "A"), ("2025-04-01", "A"), ("2026-01-01", "B")]
        ]
    )
    meetings = [
        dict(
            category="work",
            participant="c1",
            subject="Review",
            mode="virtual",
            phase=i,
            iri="urn:event" + str(i),
            id=str(i),
            recurring=True,
            start=p["start"] + "T09:00:00",
            end=p["start"] + "T10:00:00",
        )
        for i, p in enumerate(env["contexts"])
    ]
    return env, dict(
        events=meetings,
        busy={x["start"][:10]: [[x["start"], x["end"], x["id"]]] for x in meetings},
    )


def test_time_and_group():
    env, v = example()
    assert [ctx_for(env, t, 2) for t in ("2025-03-31", "2025-04-01", "2026-01-01")] == [
        0,
        1,
        2,
    ]
    assert ctx_for(env, "2026-04-01", 1) == 1
    assert [len(x) for x in groups(v, env)[0].values()] == [2, 1]


def verdict(choice):
    return {
        "quarter": {
            "verify": {"g1": {"approved": True}},
            "editor": {"g1": {"choice": choice}},
        }
    }


def test_protected_group():
    env, v = example()
    assert not apply(Graph(), Graph(), env, v, verdict("shift=15"))[0]["applied"]


def test_annotated_body():
    g = Graph()
    a = Graph()
    mail = URIRef("urn:m")
    n = URIRef("urn:n")
    g.add((mail, P.emailBody, Literal("original", lang="en")))
    a.add((n, P.mentionSource, mail))
    a.add((n, P.mentionField, P.emailBody))
    with pytest.raises(ValueError):
        replace_body(g, a, mail, "original", "replacement")
    assert str(g.value(mail, P.emailBody)) == "original"


def test_atomic_contact_change_preserves_references():
    env, v = example()
    g = Graph()
    a = Graph()
    old, new, mail, m = [URIRef("urn:" + k) for k in ("old", "new", "mail", "mention")]
    g.add((new, S.name, Literal("Emma Next")))
    for ev in v["events"]:
        for predicate in (S.organizer, S.attendee, P.involvesEntity):
            g.add((URIRef(ev["iri"]), predicate, old))
    g.add((mail, S.about, URIRef("urn:event0")))
    g.add((mail, P.emailBody, Literal("Notes from Review", lang="en")))
    g.add((mail, P.senderName, Literal("Eva First", lang="en")))
    for pred in (S.sender, P.involvesEntity):
        g.add((mail, pred, old))
    for prop, obj in (
        (P.mentionSource, mail),
        (P.mentionField, P.senderName),
        (P.surfaceForm, Literal("Eva First", datatype=XSD.string)),
        (P.mentionsEntity, old),
    ):
        a.add((m, prop, obj))
    g.add((URIRef("urn:event1"), S.name, Literal("Meeting with Eva")))
    assert not apply(g, a, env, v, verdict("contact=c2"))[0]["applied"]
    assert g.value(mail, S.sender) == old
    g.remove((URIRef("urn:event1"), S.name, None))
    assert apply(g, a, env, v, verdict("contact=c2"))[0]["applied"]
    assert g.value(mail, S.sender) == new and a.value(m, P.mentionsEntity) == new
    assert str(a.value(m, P.surfaceForm)) == "Emma Next"
    assert g.value(URIRef("urn:event2"), S.attendee) == old


def test_time_change():
    env, v = example()
    v["events"] = v["events"][:1]
    x = v["events"][0]
    x["recurring"] = False
    g = Graph()
    e = URIRef(x["iri"])
    ann = Graph()
    for prop, s in [(S.startDate, x["start"]), (S.endDate, x["end"])]:
        g.add((e, prop, Literal(s, datatype=XSD.dateTime)))
    row = v["busy"][x["start"][:10]]
    row.append(["2024-01-01T10:10:00", "2024-01-01T10:30:00", "next"])
    assert not apply(g, ann, env, v, verdict("shift=15"))[0]["applied"]
    assert apply(g, ann, env, v, verdict("shift=-15"))[0]["applied"]
    assert str(g.value(e, S.startDate)).endswith("08:45:00")


def test_not_school_contacts():
    from privpkg.generator.contacts import role_kind

    for s in (
        "school administrator",
        "School teacher",
        "daycare staff",
        "school secretary",
        "childminder",
    ):
        assert role_kind(s) == "personal"
    for s in (
        "workplace administrator",
        "team member",
        "administrative staff",
        "manager",
    ):
        assert role_kind(s) == "work"


def test_recurrence_across_routines():
    from datetime import date

    from paired_long.cadence import instances, signature

    p = dict(
        start="2024-12-01",
        holidays=["2024-12-25"],
        blocked=[["2025-01-08", "2025-01-10"]],
        work_routines=[
            dict(
                title="Weekly Planning",
                day_of_week=2,
                hour=11,
                duration_min=60,
                frequency="weekly",
            )
        ],
        lookup={"c1": "urn:first"},
    )
    choices = {"Weekly Planning": {"contact": "c1", "mode": "office"}}
    before = instances(p, p["start"], "2025-02-28", choices)
    after = instances(dict(p, start="2025-01-01"), p["start"], "2025-02-28", choices)
    assert [r for r in before if r["start"] >= "2025-01-01"] == after
    weeks = [date.fromisoformat(x["start"][:10]).isocalendar()[:2] for x in before]
    assert len(set(weeks)) == len(weeks) == 11
    assert {x["contact"] for x in before} == {"urn:first"}
    assert signature("weekly team sync") == signature("Team sync")
    assert all(x["start"][:10] not in ("2024-12-25", "2025-01-08") for x in before)
    new = instances(
        dict(p, start="2025-02-01", lookup={"c1": "urn:next"}),
        "2025-02-01",
        "2025-02-28",
        choices,
    )
    assert len(new) == 4 and all(r["contact"] == "urn:next" for r in new)


def test_caps_use_earlier_history():
    from longitudinal_design import specification
    from paired_long.base import CASE, DATA
    from paired_long.cadence import limited

    cfg = specification(CASE, DATA)[0].generation_config.realism
    sample = [
        dict(title="School Parent Evening", uid=str(i), start=str(d), recurring=False)
        for i, d in enumerate(
            ["2025-01-02", "2025-03-03", "2025-06-02", "2025-10-12", "2026-01-05"]
        )
    ]
    rows, removed = limited(sample[2:], sample[:2], cfg)
    assert rows == [sample[2], sample[4]] and len(removed) == 1


def test_weekly_distinct_from_ad_hoc():
    from paired_long.measure import cadence

    env, v = example()
    for c in env["contexts"]:
        c["work_routines"] = [
            dict(title="Weekly Team Sync", frequency="weekly", day_of_week=0)
        ]
    m = dict(v["events"][0], subject="Weekly Team Sync")
    extra = dict(m, id="extra", subject="Team Sync", recurring=False)
    assert cadence([m, extra], env)["occurrences"] == {"Weekly Team Sync": 1}
    assert cadence([m, extra], env)["excess"] == 0
    assert cadence([m, dict(m, id="duplicate")], env)["excess"] == 1


def test_series_survives_move_and_absence():
    from paired_long.cadence import instances

    p = dict(
        start="2024-12-01",
        holidays=[],
        blocked=[],
        work_routines=[
            dict(
                title="Study",
                day_of_week=2,
                hour=11,
                duration_min=60,
                frequency="biweekly",
            )
        ],
        lookup={"c1": "urn:first"},
    )
    choices = {"Study": {"contact": "c1", "mode": "office"}}
    before = instances(p, p["start"], "2025-02-28", choices)
    after = instances(dict(p, start="2025-01-06"), p["start"], "2025-02-28", choices)
    assert after == [x for x in before if x["start"] >= "2025-01-06"]


def test_system_code_is_not_a_name():
    from paired_long.text_gate import guard

    env, v = example()
    v["mail"] = [dict(id="m1", meeting="0", body="Review with Eva")]
    rows = {
        "m1": dict(
            before="Notes from review with Eva", after="Notes from review with c1"
        )
    }
    reasons = guard(rows, v, env)
    assert rows["m1"]["after"] == rows["m1"]["before"]
    assert reasons[0]["reason"] == "internal identifier in prose"


def test_client_travel_retained_separately():
    from types import SimpleNamespace

    from privpkg.generator.venues import travel_purposes

    home = SimpleNamespace(place_type="home", key="residence")
    visit = SimpleNamespace(place_type="client_site", key="client")
    work = SimpleNamespace(place_type="workplace", key="workplace")
    assert travel_purposes(home, visit) == ("travel_depart", "travel_arrive")
    assert travel_purposes(visit, home) == ("travel_depart", "travel_arrive")
    assert travel_purposes(home, work) == ("commute_depart", "commute_arrive")
    assert travel_purposes(work, home) == ("commute_depart", "commute_return")
