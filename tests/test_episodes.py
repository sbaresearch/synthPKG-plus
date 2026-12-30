from datetime import date

import pytest
from rdflib import RDF, Dataset, Literal, URIRef

from privpkg.episodes.context import SIOC, History
from privpkg.episodes.graph import apply_text, generate, read_text
from privpkg.episodes.model import Model
from privpkg.episodes.plan import validate
from privpkg.episodes.refine import bundle, day_only_repair, screen
from privpkg.episodes.writing import specifications
from privpkg.namespaces import LLMP
from privpkg.namespaces import NAMED_GRAPHS as NG
from privpkg.namespaces import PRIVPKG as SP
from privpkg.namespaces import SCHEMA as S


def test_missing_cache_is_offline(tmp_path):
    with pytest.raises(RuntimeError, match="No cached"):
        Model(tmp_path)("write", "json", {}, 100)


@pytest.mark.parametrize("bad", [["E01", "E01"], ["E01"], ["E01", "E09"]])
def test_bad_event_ids(bad):
    obj = {
        "projects": [
            {
                "name": "one",
                "goal": "x",
                "responsibility": "a",
                "constraint": "b",
                "steps": [{"id": k, "purpose": "a", "outcome": "b"} for k in bad],
            }
        ]
    }
    with pytest.raises(ValueError):
        validate(obj, [{"id": "E01"}, {"id": "E02"}])


@pytest.mark.parametrize(
    "field,value",
    [
        ("date", "2026-03-04"),
        ("note", ""),
        ("message", "See you at 12:45."),
        ("document", "New file"),
    ],
)
def test_inadmissible_change(field, value):
    before = {
        "E01": {
            "text": {"note": "Read notes", "message": "Watch for the update."},
            "sent": "2026-03-02",
            "date": "2026-03-01",
        }
    }
    assert not screen(
        before, [{"id": "E01", "reason": "test", "patch": {field: value}}]
    )[0]


@pytest.mark.parametrize(
    "original,proposed,expected",
    [
        ("Thanks for meeting today.", "Thanks for meeting.", True),
        ("Good talking today.", "Good talking.", True),
        ("Good talking today.", "Good talking. I changed the date.", False),
        ("I sent the file today.", "I sent the file.", False),
        ("Good talking yesterday.", "Good talking.", False),
        (
            "Thanks for meeting today and yesterday.",
            "Thanks for meeting and yesterday.",
            False,
        ),
    ],
)
def test_day_change(original, proposed, expected):
    row = {
        "text": {"message": original},
        "sent": "2026-03-02",
        "date": "2026-03-01",
        "sent_minus_event_days": 1,
    }
    assert day_only_repair(row, {"message": proposed}) == expected
    assert not day_only_repair(
        dict(row, sent_minus_event_days=0), {"message": proposed}
    )


def test_preserve_graph_and_late_message(tmp_path):
    ds = Dataset()
    g = ds.graph(NG["observed_pkg"])
    pt = ds.graph(NG["private_truth"])
    p, c, e, f, m = [URIRef("urn:test:" + x) for x in "pcefm"]
    pt.add((p, RDF.type, LLMP.LLMPersona))
    for day, node in [(1, e), (2, f)]:
        for pred, obj in [
            (RDF.type, S.Event),
            (S.name, Literal("Lab")),
            (S.attendee, p),
            (S.attendee, c),
            (S.startDate, Literal(f"2026-03-{day:02d}T10:00:00")),
            (S.endDate, Literal(f"2026-03-{day:02d}T11:00:00")),
            (SP.eventCategory, Literal("education")),
        ]:
            g.add((node, pred, obj))
    for pred, obj in [
        (RDF.type, SIOC.Thread),
        (S.about, f),
        (S.sender, c),
        (S.recipient, p),
        (S.dateCreated, Literal(date(2026, 3, 3))),
        (SP.emailBody, Literal("outside")),
    ]:
        g.add((m, pred, obj))
    path = tmp_path / "in.nq"
    ds.serialize(path, format="nquads")
    h = History(path, "2026-03-01", "2026-03-02")
    project = {
        "name": "Lab book",
        "goal": "Learn",
        "constraint": "Books",
        "responsibility": "Review",
        "steps": [{"id": k, "purpose": "prepare", "outcome": "done"} for k in h.events],
    }
    plan = {"projects": [project]}
    specs = specifications(h, plan)
    texts = {
        k: {field: "Some notes" for field in r["fields"]} for k, r in specs.items()
    }
    generate(h, plan, specs, texts, "mock")
    assert set(bundle(h)) == set(h.events)
    assert h.obs.value(m, SP.emailBody) == Literal("outside")
    fixed = set(h.obs)
    protected = set(h.private)
    apply_text(h, texts)
    assert set(h.obs) == fixed
    with pytest.raises(ValueError):
        apply_text(h, {"E01": {}})
    assert set(h.private) == protected
    assert set(h.obs) == fixed
    assert read_text(h) == texts
