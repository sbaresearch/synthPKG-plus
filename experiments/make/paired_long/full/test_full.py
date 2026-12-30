"""Regression checks independent of model responses."""

import pytest
from paired_long.base import NG, P, S
from paired_long.full.apply import apply_one
from paired_long.full.evidence import overlaps, slots
from paired_long.full.judge import present
from privpkg.namespaces import LLMP
from rdflib import RDF, Dataset, Literal, URIRef


def example():
    ds = Dataset()
    g = ds.graph(NG["observed_pkg"])
    me, call, event = [URIRef("urn:" + k) for k in ("persona", "call", "event")]
    g.add((me, RDF.type, LLMP.LLMPersona))
    for n, typ in ((call, P.CallEvent), (event, S.Event)):
        g.add((n, RDF.type, typ))
        g.add((n, S.startDate, Literal("2025-03-01T10:00:00")))
    g.add((call, P.callDuration, Literal(123)))
    g.add((event, S.endDate, Literal("2025-03-01T11:00:00")))
    g.add((event, S.name, Literal("Study")))
    return ds, g, call, event


def test_overlap_uses_identifiers():
    ds, g, c, e = example()
    old = overlaps(g)
    assert len(old) == 1
    g.set((e, S.name, Literal("Reading")))
    assert old == overlaps(g)
    g.set((c, S.startDate, Literal("2025-03-01T11:00:00")))
    assert not overlaps(g)


def test_call_protection():
    ds, g, c, e = example()
    day = "2025-03-01"
    busy = {day: [(600, 660, "Study")]}
    data = [
        day,
        "10:00",
        "10:03",
        "relative",
        "outgoing",
        [["10:00", "11:00", "Study"]],
        ["11:15", "11:00"],
    ]
    idx = {"C": dict(data=data, nodes=[str(c)])}

    def move(target):
        return apply_one(ds, {}, idx, busy, dict(action="time", value=target, key="C"))

    with pytest.raises(ValueError, match="unoffered"):
        move("12:45")
    with pytest.raises(ValueError, match="conflict"):
        move("11:00")
    assert len(overlaps(g)) == 1
    changed = move("11:15")
    assert not overlaps(g) and int(g.value(c, P.callDuration)) == 123
    assert changed["before"] == "10:00" and changed["after"] == "11:15"
    info = present(dict(action="time", **changed))
    assert (
        "before" not in info and "11:15" not in str(info) and info["call_minutes"] == 3
    )


def test_protected_care():
    ds, g, c, e = example()
    title = "School drop-off"
    g.set((e, S.name, Literal(title)))
    idx = {
        "R": dict(
            data=[0, title, "school", 1, "2025-03-01", "2025-03-01", [10], []],
            nodes=[str(e)],
        )
    }
    with pytest.raises(ValueError, match="protected"):
        apply_one(ds, {}, idx, {}, dict(action="activity", key="R", value="Exercise"))
    assert str(g.value(e, S.name)) == title


def test_slots():
    starts = slots("2025-03-01", 12, [(580, 660, "lesson")])
    assert "11:15" in starts and "11:00" not in starts and "09:30" not in starts


def test_linked_seller():
    ds, g, c, e = example()
    order = URIRef("urn:order")
    mail = URIRef("urn:mail")
    g.add((order, S.seller, Literal("Old")))
    g.add((mail, S.about, order))
    g.add((mail, P.emailBody, Literal("Receipt from Old")))
    idx = {"O": dict(data=[0, "Old", "goods", 1, []], nodes=[str(order)])}
    apply_one(ds, {}, idx, {}, dict(key="O", action="retailer", value="New"))
    assert str(g.value(mail, P.emailBody)) == "Receipt from New"
    assert str(g.value(order, S.seller)) == "New"
