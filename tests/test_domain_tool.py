"""``synthpkg domains check`` passes on the repository and catches each kind of broken registration."""
from __future__ import annotations

import pytest
from rdflib import Literal, RDF, URIRef

from privpkg import domain_tool as dt

from tests import toy_domain
from privpkg.domains import DOMAIN_NAMES


def _ctx():
    ctx = dt.static_context()
    from privpkg.generator.instantiation import BACKBONE_CONSUMERS
    ctx["consumers"] = BACKBONE_CONSUMERS
    from privpkg.domains import declared_reads
    ctx["reads"] = declared_reads()
    return ctx


def _fails(findings):
    return [f for f in findings if f.status == dt.FAIL]


def test_the_repository_registers_every_domain():
    assert not _fails(dt.check()), [f"{f.domain}: {f.check}: {f.detail}" for f in _fails(dt.check())]


def test_hard_coded_counts_must_follow_the_registry():
    findings = dt.check_counts(len(DOMAIN_NAMES) + 1)
    failed = [f for f in findings if f.status == dt.FAIL]
    assert len(failed) == len(dt.COUNT_RULES)        # every count of all domains is wrong
    assert len(findings) - len(failed) == len(dt.ADDITIONAL_COUNT_RULES)   # this one is not


def test_a_term_missing_from_the_ontology_fails():
    findings = dt.check_domain("hobbies", dt.ontology_terms() - {"HobbyPeriod"}, _ctx())
    assert any(f.check == "ontology terms declared" and "HobbyPeriod" in f.detail
               for f in _fails(findings))


def test_a_period_kind_without_a_timeline_shape_fails():
    ctx = _ctx()
    ctx["kind_shapes"] = {k: c for k, c in ctx["kind_shapes"].items() if k != "hobby"}
    assert any(f.check == "period kind has a timeline shape"
               for f in _fails(dt.check_domain("hobbies", dt.ontology_terms(), ctx)))


def test_a_domain_missing_from_the_history_lists_fails():
    ctx = _ctx()
    ctx["longitudinal"] = {k: v - {"hobbies"} for k, v in ctx["longitudinal"].items()}
    assert any(f.check == "longitudinal histories"
               for f in _fails(dt.check_domain("hobbies", dt.ontology_terms(), ctx)))


def test_the_output_rules_catch_a_projection_that_breaks_them(monkeypatch):
    """A rogue projection mints a shared-place IRI, links to a node nobody creates and
    gives the owner a different value for something the core states once."""
    from privpkg.projections import PROJECTIONS
    from privpkg.projections.state import ProjectionResult
    from rdflib import Graph
    from privpkg.namespaces import DATA

    def rogue(state, kb):
        core = PROJECTIONS["core"](state, kb)
        owner = URIRef(str(DATA[state.persona.id]))
        values = {}
        for g in core:
            for p, o in g.predicate_objects(owner):
                values.setdefault(p, set()).add(o)
        pred = next(p for p, v in sorted(values.items()) if len(v) == 1 and p != RDF.type)
        out = ProjectionResult(Graph(), Graph(), Graph())
        vet = DATA[f"{state.persona.id}_place_vet"]
        out.observed.add((vet, RDF.type, URIRef("https://schema.org/Place")))
        out.observed.add((owner, URIRef("https://schema.org/knows"), DATA[f"{state.persona.id}_nowhere"]))
        out.observed.add((owner, pred, Literal("a different value")))
        return out

    monkeypatch.setitem(PROJECTIONS, "rogue", rogue)
    failed = {f.check.split(" [")[0] for f in dt.check_output(["retiree"]) if f.domain == "rogue"
              and f.status != dt.OK}
    assert failed == {"places outside the registry not shared",
                      "links point at existing nodes",
                      "agrees with the core about the owner"}


@pytest.mark.parametrize("name", ["toy_unknown"])
def test_an_unknown_domain_is_reported(name):
    assert any(f.check == "registered in domains.py" for f in _fails(dt.check([name])))


def test_a_place_described_by_two_domains_outside_the_registry_fails(monkeypatch):
    from rdflib import Graph
    from privpkg.namespaces import DATA
    from privpkg.projections import PROJECTIONS
    from privpkg.projections.state import ProjectionResult

    def describing(label):
        def project(state, kb):
            out = ProjectionResult(Graph(), Graph(), Graph())
            out.observed.add((DATA[f"{state.persona.id}_place_vet"],
                              URIRef("https://schema.org/name"), Literal(label)))
            return out
        return project

    monkeypatch.setitem(PROJECTIONS, "rogue_a", describing("Vet A"))
    monkeypatch.setitem(PROJECTIONS, "rogue_b", describing("Vet B"))
    fails = [f for f in dt.check_output(["retiree"])
             if f.domain in ("rogue_a", "rogue_b") and f.status == dt.FAIL]
    assert {f.domain for f in fails} == {"rogue_a", "rogue_b"}
    assert all("also described by" in f.detail for f in fails)


def test_the_safety_net_reports_backbone_and_file_changes():
    from privpkg.safety_net import compare
    base = {"cases": {"AT/student": {"files": {"a.ttl": "1", "b.ttl": "2"},
                                     "backbone": {"life_plan": "x", "trips": "y"}}}}
    assert compare(base, base) == []
    changed = {"cases": {"AT/student": {"files": {"a.ttl": "1", "b.ttl": "3"},
                                        "backbone": {"life_plan": "z", "trips": "y"}}}}
    report = compare(base, changed)
    assert report == ["AT/student: backbone changed: life_plan",
                      "AT/student: 1 file(s) differ: b.ttl"]


# ── domain competency questions ──────────────────────────────────────────────

def test_a_domain_answers_its_competency_questions(monkeypatch, tmp_path):
    toy_domain.install(monkeypatch, cq_dir=tmp_path)
    findings = [f for f in dt.check_output(["student", "parent_caregiver", "retiree"])
                if f.domain == "toy" and f.check.startswith("CQ ")]
    assert len(findings) == 3 and all(f.status == dt.OK for f in findings), findings
    assert any("with data" in f.detail and not f.detail.endswith(" 0 with data") for f in findings)


def test_a_projection_that_drops_data_fails_its_questions(monkeypatch, tmp_path):
    """The toy domain loses its names, the shop's too: the questions that ask for names fail,
    the count holds."""
    from privpkg.namespaces import SCHEMA
    from privpkg.projections import PROJECTIONS
    toy_domain.install(monkeypatch, cq_dir=tmp_path)
    original = PROJECTIONS["toy"]

    def nameless(state, kb):
        out = original(state, kb)
        out.observed.remove((None, SCHEMA.name, None))
        return out

    monkeypatch.setitem(PROJECTIONS, "toy", nameless)
    status = {f.check: f.status for f in dt.check_output(["parent_caregiver", "retiree"])
              if f.domain == "toy" and f.check.startswith("CQ ")}
    assert status == {"CQ toy-1 answered correctly": dt.FAIL, "CQ toy-2 answered correctly": dt.OK,
                      "CQ toy-3 answered correctly": dt.FAIL}


def test_a_question_using_an_unknown_term_is_malformed(monkeypatch):
    bad = {"questions": [{"id": "x-1", "question": "?", "query": "SELECT ?p WHERE { ?p a synthpkg:NoSuchClass }",
                          "expect": {"count": "domain_plans.toy"}}]}
    monkeypatch.setattr(dt, "load_cqs", lambda name: bad)
    f = [f for f in dt.check_cq_file("toy", dt.ontology_terms(), _ctx()) if f.check == "CQ x-1 well formed"]
    assert f and f[0].status == dt.FAIL and "NoSuchClass" in f[0].detail


def test_domains_without_questions_are_warned_not_failed():
    f = [f for f in dt.check(["hobbies"]) if f.check == "domain competency questions"]
    assert f and f[0].status == dt.WARN


def test_a_core_domain_may_not_read_contributions():
    ctx = _ctx()
    ctx["reads"] = dict(ctx["reads"], housing=("life_plan", "contributed_places"))
    found = {f.check: f for f in dt.check_domain("housing", dt.ontology_terms(), ctx)}
    assert found["core domain reads no contribution"].status == dt.FAIL
    found = {f.check: f for f in dt.check_domain("hobbies", dt.ontology_terms(), ctx)}
    assert found["core domain reads no contribution"].status == dt.OK


def test_a_path_steps_into_contributions_by_domain():
    from types import SimpleNamespace
    backbone = SimpleNamespace(contributed_places=(("toy", ("shop",)),))
    assert dt._resolve(backbone, "contributed_places.toy") == ["shop"]
    assert dt._resolve(backbone, "contributed_places.hobbies") == []
