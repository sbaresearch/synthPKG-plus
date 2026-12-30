import pytest
from paired_long.base import NG, P, S
from paired_long.pipeline.edits import social
from privpkg.generator.call_schedule import coordinate
from rdflib import RDF, Dataset, Literal, URIRef
from rdflib.namespace import FOAF


def u(s):
    return URIRef("urn:" + s)


def stamp(s):
    return Literal("2026-03-26T" + s + ":00")


def sample():
    ds = Dataset()
    g = ds.graph(NG["observed_pkg"])
    g.add((u("event"), RDF.type, S.Event))
    g.add((u("event"), S.startDate, stamp("10:00")))
    g.add((u("event"), S.endDate, stamp("11:00")))
    g.add((u("p"), P.hasCall, u("call")))
    g.add((u("call"), S.startDate, stamp("10:10")))
    g.add((u("call"), P.callDuration, Literal(300)))
    cfg = dict(
        call_placement=dict(
            enabled=True,
            step_minutes=15,
            hours=[8, 21],
            office_hours=[9, 17],
            buffer_minutes=5,
        )
    )
    return ds, g, cfg


def test_same_day_idempotent():
    ds, g, cfg = sample()
    assert coordinate(g, u("p"), cfg) == dict(proposed=1, rescheduled=1)
    assert g.value(u("call"), S.startDate) == stamp("09:45")
    assert coordinate(g, u("p"), cfg) == dict(proposed=1)


def test_preserve_if_impossible():
    ds, g, cfg = sample()
    cfg["call_placement"]["hours"] = [10, 11]
    assert coordinate(g, u("p"), cfg) == dict(proposed=1, unresolved=1)
    assert g.value(u("call"), S.startDate) == stamp("10:10")


def test_travel_uses_linked_journeys():
    ds, g, cfg = sample()
    g.add((u("event"), P.eventCategory, Literal("travel")))
    g.set((u("event"), S.endDate, Literal("2026-04-04T10:00:00")))
    assert coordinate(g, u("p"), cfg) == dict(proposed=1)
    g.add((u("p"), P.hasLocationVisit, u("depart")))
    g.add((u("depart"), P.visitPurpose, Literal("travel_depart")))
    g.add((u("depart"), P.arrivalVisit, u("arrival")))
    g.add((u("depart"), S.startDate, stamp("10:00")))
    g.add((u("arrival"), S.startDate, stamp("10:50")))
    assert coordinate(g, u("p"), cfg) == dict(proposed=1, rescheduled=1)


def test_calls_do_not_displace_other_calls():
    ds, g, cfg = sample()
    g.add((u("p"), P.hasCall, u("other")))
    g.add((u("other"), S.startDate, stamp("09:45")))
    g.add((u("other"), P.callDuration, Literal(300)))
    assert coordinate(g, u("p"), cfg) == dict(proposed=2, rescheduled=1)
    assert g.value(u("call"), S.startDate) == stamp("09:30")


@pytest.mark.parametrize("explicit", [False, True])
def test_social_annotations_atomic(explicit):
    ds, g, _ = sample()
    ann = ds.graph(NG["benchmark_annotations"])
    e, a, b, m, k = map(u, ["event", "a", "b", "mail", "mention"])
    for z, r, name in [(a, "neighbor", "Anna"), (b, "friend", "Beth")]:
        g.add((z, P.contactRole, Literal(r)))
        g.add((z, FOAF.name, Literal(name)))
    for triple in [
        (e, P.eventCategory, Literal("personal")),
        (e, S.name, Literal("Walk")),
        (e, S.attendee, a),
        (e, P.involvesEntity, a),
        (m, S.about, e),
        (m, S.sender, a),
        (m, P.involvesEntity, a),
        (m, P.emailCategory, Literal("personal")),
        (m, P.senderName, Literal("Anna")),
    ]:
        g.add(triple)
    for pred, value in [
        (P.mentionSource, m),
        (P.mentionField, P.senderName),
        (P.surfaceForm, Literal("Anna")),
        (P.mentionsEntity, a),
    ]:
        ann.add((k, pred, value))
    env = {
        "contexts": [
            {"registry": {"b": {"uri": str(b), "type": "personal", "role": "friend"}}}
        ]
    }
    args = (
        ds,
        env,
        dict(nodes=[str(e)], data=[0, "Walk", "Park", 1, "", "", "", ["neighbor"]]),
        dict(old="neighbor", value="friend"),
    )
    if explicit:
        g.add((m, P.emailBody, Literal("From Anna")))
        old = set(g), set(ann)
        with pytest.raises(ValueError, match="explicit name"):
            social(*args)
        assert (set(g), set(ann)) == old
    else:
        assert social(*args)["messages"] == 1
        assert (
            g.value(m, S.sender)
            == g.value(e, S.attendee)
            == ann.value(k, P.mentionsEntity)
            == b
        )
        assert (
            g.value(m, P.senderName) == ann.value(k, P.surfaceForm) == Literal("Beth")
        )


@pytest.mark.parametrize(
    "extra,price,keep", [(False, 51, True), (False, 52, False), (True, 51, False)]
)
def test_notice_before_transition_requires_unique_unchanged_payment(extra, price, keep):
    from datetime import date
    from types import SimpleNamespace

    from privpkg.generator.longitudinal import _advance_notices
    from rdflib import Graph

    def phase(start, n, amount):
        fg = Graph()
        for k, v in [
            (S.name, "Pass"),
            (S.orderDate, "2024-07-07"),
            (S.price, amount),
            (S.priceCurrency, "EUR"),
            (P.transactionCategory, "transport"),
        ]:
            fg.add((n, k, Literal(v)))
        return SimpleNamespace(
            start=start,
            dates={n: date(2024, 7, 7)},
            emitted={
                "finance": SimpleNamespace(observed=fg),
                "communication": SimpleNamespace(observed=Graph()),
            },
        )

    a = phase(date(2024, 1, 1), u("first"), 51)
    a.dates[u("notice")] = date(2024, 6, 28)
    a.emitted["communication"].observed.add((u("notice"), S.about, u("first")))
    b = phase(date(2024, 7, 1), u("second"), price)
    if extra:
        fg = b.emitted["finance"].observed
        for k, v in list(fg.predicate_objects(u("second"))):
            fg.add((u("other"), k, v))
    saved, alias = _advance_notices([a, b])
    assert bool(saved[0]) == bool(alias[1]) == keep
    if keep:
        assert (
            saved[0][u("notice")][1]
            == alias[1][u("second")]
            == u("first_from_2024-01-01")
        )
