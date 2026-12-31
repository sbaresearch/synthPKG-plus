"""A throwaway optional domain for tests: never part of the generator or its data.

``install(monkeypatch)`` registers it for one test as ``privpkg.projections.toy``: an
optional domain with both hooks, its own plan (``timeline.toy_plans``) and one contributed
place, plus competency questions. The hook machinery, ``--without`` and the domain checks
are tested with it, so no fictional domain has to live in the registry. monkeypatch undoes
every change when the test ends.
"""
from __future__ import annotations

import sys
from types import MappingProxyType

from rdflib import Literal, RDF, XSD

from privpkg.contributions import contributed, contributed_place, own_plan
from privpkg.generator.phases import LeisurePeriod, plan_start
from privpkg.namespaces import PRIVPKG as SP, SCHEMA as S
from privpkg.projections.periods import graphs, period

NAME = "toy"
READS = ("contributed_places", "domain_plans")
CONFIG_KEY = "toy_plans"
COVERAGE = {"student": {"items": ["Kite"]}, "parent_caregiver": {"items": ["Yo-yo", "Top"]}}

QUESTIONS = """\
domain: toy
questions:
  - id: toy-1
    question: Which toys does the person have, and since when?
    query: |
      SELECT ?name ?start WHERE {
        ?p a synthpkg:ToyPeriod ; synthpkg:owner ?owner ; schema:name ?name ; schema:startDate ?start .
      }
    expect:
      rows: domain_plans.toy
      columns: {name: name, start: start_date}
  - id: toy-2
    question: How many toys does the person have?
    query: |
      SELECT (COUNT(?p) AS ?n) WHERE { ?p a synthpkg:ToyPeriod ; synthpkg:owner ?owner . }
    expect:
      count: domain_plans.toy
  - id: toy-3
    question: Which shop repairs the toys?
    query: |
      SELECT DISTINCT ?name WHERE {
        ?p a synthpkg:ToyPeriod ; synthpkg:owner ?owner ; synthpkg:toyShop ?s . ?s schema:name ?name .
      }
    expect:
      rows: contributed_places.toy
      columns: {name: name}
"""


def build_plan(persona, life_plan, rng):
    options = persona.generation_config.timeline.get(CONFIG_KEY, ())
    option = rng.choice(options) if options else {}
    return tuple(LeisurePeriod(name, plan_start(persona)) for name in option.get("items", ()))


def contribute_places(persona, life_plan, own_plan, rng):
    """A repair shop in the town of the first home, if the persona has a toy."""
    if not own_plan:
        return ()
    town = life_plan.housing_phases[0].city if life_plan.housing_phases else persona.city
    return (contributed_place(persona, NAME, "shop", f"{town} Toy Repair", "toy_shop"),)


def project(state, kb):
    out = graphs()
    shop = next(iter(contributed(state.backbone, NAME)), None)
    if shop is not None:
        out.observed.add((shop.iri, RDF.type, S.Place))
        out.observed.add((shop.iri, S.name, Literal(shop.name, lang="en")))
        out.observed.add((shop.iri, SP.placeType, Literal(shop.place_type, datatype=XSD.string)))
    for i, item in enumerate(own_plan(state.backbone, NAME)):
        node = period(out.observed, state.persona, f"toy_{i}", SP.ToyPeriod, "toy",
                      item.start_date, item.end_date, item.name)
        if shop is not None:
            out.observed.add((node, SP.toyShop, shop.iri))
    return out


def install(monkeypatch, cq_dir=None):
    """Register the toy domain for the current test; with ``cq_dir``, also its questions."""
    from privpkg import domain_check, domain_tool, domains
    from privpkg.generator import instantiation
    from privpkg.projections import PROJECTIONS

    module = sys.modules[__name__]
    monkeypatch.setitem(sys.modules, f"privpkg.projections.{NAME}", module)
    additional = MappingProxyType({**domains.ADDITIONAL_DOMAINS, NAME: NAME})
    names = domains.DOMAIN_NAMES + (NAME,)
    # Modules that copied the registry when they were imported get the toy domain too.
    for holder in (domains, instantiation, domain_check):
        if hasattr(holder, "ADDITIONAL_DOMAINS"):
            monkeypatch.setattr(holder, "ADDITIONAL_DOMAINS", additional)
    for holder in (domains, domain_check):
        monkeypatch.setattr(holder, "DOMAIN_NAMES", names)
    monkeypatch.setattr(domains, "OPTIONAL_DOMAINS", domains.OPTIONAL_DOMAINS + (NAME,))
    monkeypatch.setattr(domains, "PERIOD_DOMAINS", MappingProxyType({**domains.PERIOD_DOMAINS, NAME: NAME}))
    real_reads = domains.declared_reads
    monkeypatch.setattr(domains, "declared_reads", lambda: {**real_reads(), NAME: READS})
    monkeypatch.setitem(PROJECTIONS, NAME, project)
    if cq_dir is not None:
        (cq_dir / f"{NAME}.yaml").write_text(QUESTIONS, encoding="utf-8")
        monkeypatch.setattr(domain_tool, "CQ_DIR", cq_dir)
    return module
