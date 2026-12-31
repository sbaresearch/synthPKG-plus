"""Run the capability check with offline fictional profiles."""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
import os
from unittest.mock import patch
from pathlib import Path

from rdflib import ConjunctiveGraph, Graph, RDF
from rdflib.namespace import FOAF
from pyshacl import validate

from privpkg.config.generation_config import DEFAULT_GEN_CONFIG
from privpkg.config.locale_config import get_locale
from privpkg.domains import ADDITIONAL_DOMAINS, DOMAIN_NAMES
from privpkg.generator.instantiation import PKGC, add_instantiation_description
from privpkg.generator.main import _build_narrative
from privpkg.generator.personas import PersonaFactory
from privpkg.namespaces import DATA, NAMED_GRAPHS, PRIVPKG as SP, SCHEMA as S, persona_scope
from privpkg.projections import BackgroundKnowledge, PROJECTIONS, build_generator_state, run_projections

ROOT = Path(__file__).resolve().parents[1]
# Explicit fictional inputs. The three cases exercise different applicability conditions.
CASES = {
    "student": {"clubs": ["Community Book Club"]},
    "parent_caregiver": {"hobbies": ["Photography"]},
    "retiree": {"hobbies": ["Rowing"], "clubs": ["Riverside Rowing Club"]},
}


def coverage_options(archetype):
    """Each domain's fixed option for this profile: its module's CONFIG_KEY and COVERAGE."""
    import importlib
    out = {}
    for name in DOMAIN_NAMES:
        module = importlib.import_module(f"privpkg.projections.{name}")
        key = getattr(module, "CONFIG_KEY", None)
        if key and hasattr(module, "COVERAGE"):
            out[key] = [module.COVERAGE.get(archetype, {})]
    return out


def require(ok, message):
    if not ok:
        raise ValueError(message)


def conforms(graph, filename):
    shapes = Graph().parse(ROOT / "ontology" / filename)
    ok, _, detail = validate(graph, shacl_graph=shapes, inference="none")
    require(ok, str(detail))
    return True


def check_profile(archetype, leisure, seed=42):
    config = replace(DEFAULT_GEN_CONFIG, timeline=dict(
        DEFAULT_GEN_CONFIG.timeline, leisure_plans=[leisure], **coverage_options(archetype)))
    locale = get_locale("AT")
    # Use the same offline address fallback even when OSM data is locally cached.
    with patch.dict(os.environ, {"SYNTHPKG_ALLOW_NO_OSM": "1"}), patch(
            "privpkg.generator.personas._osm_grounded_locations", return_value=(None, None, {})):
        persona = PersonaFactory(seed=seed, locale_config=locale,
                                 generation_config=config).generate(archetype)
    with persona_scope(persona):
        state = build_generator_state(persona, _build_narrative(persona, None, None),
                                      sensor_days=2)
        kb = BackgroundKnowledge(locale, config)
        observations = {}
        for name in DOMAIN_NAMES:
            result = PROJECTIONS[name](state, kb)
            observations[name] = {key: len(g) for key, g in zip(result._fields, result)}
            if name in ADDITIONAL_DOMAINS:
                target = result.private if name == "family_care" else result.observed
                for item in target.subjects(RDF.type, SP.Period):
                    require(set(target.objects(item, SP.owner)) == {DATA[persona.id]}, name)
                    require(str(target.value(item, SP.kind)) == ADDITIONAL_DOMAINS[name], name)
        first, reverse = ConjunctiveGraph(), ConjunctiveGraph()
        run_projections(state, kb, first)
        run_projections(state, kb, reverse, order=list(reversed(PROJECTIONS)))
        for key in ("observed_pkg", "private_truth", "benchmark_annotations"):
            iri = NAMED_GRAPHS[key]
            require(set(first.get_context(iri)) == set(reverse.get_context(iri)),
                    f"Order dependence in {key}")
        g = first.get_context(NAMED_GRAPHS["observed_pkg"])
        private = first.get_context(NAMED_GRAPHS["private_truth"])
        # Predicted by the explicit profile or leisure fixture, independent of graph counts.
        require((None, RDF.type, SP.HousingPhase) in g, "No residence")
        require(((None, RDF.type, SP.HobbyPeriod) in g) == bool(leisure.get("hobbies")), "Hobby")
        require(((None, RDF.type, SP.ClubMembership) in g) == bool(leisure.get("clubs")), "Club")
        require(not list(g.subjects(RDF.type, SP.Parenting)), "Private parenting exposed")
        if archetype == "student":
            require((None, RDF.type, SP.EducationPhase) in g, "Enrolment")
        if archetype == "parent_caregiver":
            require(any((child, RDF.type, FOAF.Person) in private
                        for child in private.objects(None, SP.dependent)), "Dependent")
        require(((None, RDF.type, SP.RetirementPeriod) in g) == (archetype == "retiree"),
                "Unexpected retirement state")
        if archetype == "retiree":
            require(any((payment, RDF.type, SP.Transaction) in g
                        for r in g.subjects(RDF.type, SP.RetirementPeriod)
                        for payment in g.subjects(SP.period, r)), "Pension")
        for home in g.subjects(RDF.type, SP.HousingPhase):
            asset = g.value(home, SP.asset)
            titles = [p for p in g.subjects(SP.asset, asset) if (p, RDF.type, SP.Ownership) in g]
            require(bool(titles) == (str(g.value(home, SP.housingTenure)) in {"owner", "owned"}),
                    "Tenure and ownership disagree")
        return {"triples_per_projection": observations, "reverse_order_equal": True,
                "observed_shapes": conforms(g, "shapes.ttl"),
                "observed_period_shapes": conforms(g, "shapes-timeline.ttl")}


def check_domains():
    description = Graph()
    inst = add_instantiation_description(description, "domain-check", locales=("AT",))
    declared = set(description.objects(inst, PKGC.declaresDomain))
    require(len(declared) == len(DOMAIN_NAMES) == 17, "Expected 17 declared domains")
    modules = {str(description.value(d, PKGC.projectionModule)) for d in declared}
    require(modules == {PROJECTIONS[d].__module__ for d in DOMAIN_NAMES}, "Module mismatch")
    profiles = {key: check_profile(key, plan) for key, plan in CASES.items()}
    active = [d for d in DOMAIN_NAMES if any(
        p["triples_per_projection"][d]["observed"] or p["triples_per_projection"][d]["private"]
        for p in profiles.values())]
    require(active == list(DOMAIN_NAMES), "A registered domain produced no facts in the coverage cases")
    return {"seed": 42, "locale": "AT", "sensor_days": 2, "locations": "Faker", "llm": False,
            "leisure_inputs": CASES, "active_counts": {k: sum(bool(c["observed"] or c["private"])
                for c in v["triples_per_projection"].values()) for k, v in profiles.items()}, "declared": list(DOMAIN_NAMES),
            "configuration_shapes": conforms(description, "shapes-config.ttl"),
            "active_across_profiles": active, "profiles": profiles}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = json.dumps(check_domains(), indent=2)
    if args.out:
        args.out.write_text(report + "\n", encoding="utf-8")
    else:
        print(report)
