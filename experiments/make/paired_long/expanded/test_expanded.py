from datetime import datetime

from paired_long.base import P, S
from paired_long.expanded.behaviour import bridges, free, timing
from paired_long.expanded.communication import documents, veto
from paired_long.expanded.evaluation import classify
from paired_long.expanded.export import add_message
from privpkg.namespaces import LLMP
from rdflib import RDF, Graph, Literal, URIRef
from rdflib.namespace import FOAF


def sample(d="2026-03-03"):
    event = dict(
        id="e1",
        category="work",
        start=d + "T11:00:00",
        end=d + "T12:00:00",
        mode="virtual",
        site="Zoom",
        phase=0,
        subject="Project review",
        annotated=False,
        recurring=True,
        participant="c3",
    )
    env = dict(
        end="2026-12-31",
        contexts=[
            dict(
                employer="A",
                start="2026-03-01",
                role="analyst",
                registry={"c3": dict(role="co-author")},
            ),
            dict(
                transition="job_change",
                start="2026-04-20",
                employer="B",
                role="scientist",
                blocked=[],
                holidays=[],
            ),
        ],
    )
    v = dict(events=[event], mail=[dict(id="m1", meeting="e1", sent=d)], busy={d: []})
    return env, v


def test_controls():
    assert classify("before", "after") == "disagreement"
    assert classify("equal", "equal") == "equal"


def test_no_predating_role():
    env, v = sample("2026-03-02")
    assert not documents(v, env)["m1"]["invitation_date"]
    env, v = sample()
    assert documents(v, env)["m1"]["invitation_date"] == "2026-03-02"


def test_message_protection():
    env, v = sample()
    x = documents(v, env)["m1"]
    a = "Zoom, 2026-03-03 at 11:00"
    assert veto(a, a.replace("Zoom", "Teams"), x)
    assert veto(a, a.replace("11:00", "12:00"), x)
    assert veto(a, a + " c36", x)
    assert veto(a, a.replace("03-03", "04-04"), x)
    assert not veto(a, a + " for the project review.", x)


def test_repeated_timing_requires_every_date_to_be_free():
    _, v = sample()
    e = v["events"][0]
    assert not timing([e], v)
    v["mail"] = []
    assert "time=10:00" in timing([e], v)
    e2 = dict(e, start="2026-03-04T11:00:00", end="2026-03-04T12:00:00", id="e2")
    v["busy"]["2026-03-04"] = [["2026-03-04T09:30:00", "2026-03-04T10:30:00", "other"]]
    assert "time=10:00" not in timing([e, e2], v)
    assert not free(e2, datetime.fromisoformat("2026-03-04T10:00:00"), v["busy"])
    assert not timing([dict(e, mode="in_person")], v)
    assert not timing([dict(e, annotated=True)], v)


def test_continuity_screen():
    env, v = sample()
    assert not bridges(v, env)
    v["events"].append(dict(v["events"][0], start="2026-03-06T10:30:00", id="e2"))
    assert bridges(v, env)["1"]["contacts"]["c3"]["count"] == 2
    v["events"].append(
        dict(v["events"][0], start="2026-05-06T10:30:00", id="e3", phase=1)
    )
    assert not bridges(v, env)
    env["contexts"][1]["transition"] = "move"
    assert not bridges(v, env)


def test_new_message_link():
    g, a = Graph(), Graph()
    me, who, n, ev = [
        URIRef("urn:" + k) for k in ("owner", "contact", "mail", "meeting")
    ]
    g.add((me, RDF.type, LLMP.LLMPersona))
    g.add((who, FOAF.name, Literal("Kim")))
    g.add((ev, S.organizer, who))
    add_message(g, a, n, ev, "Review", "Please join.", "2026-03-02", "invitation")
    assert (
        (me, P.hasEmailThread, n) in g
        and (n, S.about, ev) in g
        and (n, S.sender, who) in g
    )
    mention = a.value(predicate=P.mentionSource, object=n)
    assert (mention, P.mentionsEntity, who) in a


def test_order_hides_original_time():
    import json

    from paired_long.expanded.assess import present

    x = dict(
        before="08:15",
        after="10:00",
        before_hours={"08:15": 1},
        after_hours={"10:00": 1},
    )
    for a, b in (("after", "before"), ("before", "after")):
        view = present(x, a, b)
        assert not any(word in json.dumps(view) for word in ("before", "after"))
        assert view["A_hours"] == {view["A"]: 1} and view["B_hours"] == {view["B"]: 1}
