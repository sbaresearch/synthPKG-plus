"""An optional domain can be switched off without changing any other domain.

For each optional domain and several archetypes (with hobbies and clubs forced on so
that every optional domain has something to say), the run with the domain off must give
every other projection exactly the output it gives with the domain on, and must not leave
links to nodes only the switched-off domain described.
"""
from __future__ import annotations

import dataclasses
import os
from unittest.mock import patch

import pytest
from rdflib import ConjunctiveGraph, Graph, Literal, RDF, URIRef
from rdflib.compare import isomorphic

from privpkg.config.generation_config import DEFAULT_GEN_CONFIG
from privpkg.config.locale_config import get_locale
from privpkg.domains import OPTIONAL_DOMAINS, active_domains
from privpkg.generator.main import _build_narrative
from privpkg.generator.personas import PersonaFactory
from privpkg.namespaces import DATA, persona_scope
from privpkg.projections import (PROJECTIONS, BackgroundKnowledge, build_generator_state,
                                 run_projections)
from privpkg.projections.state import config_hash

from tests import toy_domain

ARCHETYPES = ["retiree", "parent_caregiver", "student"]
TIMELINE = dict(DEFAULT_GEN_CONFIG.timeline, toy_plans=[{"items": ["Kite"]}],
                leisure_plans=[{"hobbies": ["Chess"], "clubs": ["Rowing club"]}])
FULL = dataclasses.replace(DEFAULT_GEN_CONFIG, timeline=TIMELINE)


def _persona(archetype, config):
    with patch.dict(os.environ, {"SYNTHPKG_ALLOW_NO_OSM": "1"}), patch(
            "privpkg.generator.personas._osm_grounded_locations", return_value=(None, None, {})):
        return PersonaFactory(seed=42, locale_config=get_locale("AT"),
                              generation_config=config).generate(archetype)


def _run(archetype, config):
    p = _persona(archetype, config)
    with persona_scope(p):
        state = build_generator_state(p, _build_narrative(p, None, None), sensor_days=2)
        kb = BackgroundKnowledge(p.locale_config, p.generation_config)
        per = {name: PROJECTIONS[name](state, kb) for name in ("core", *active_domains(config))}
        cg = ConjunctiveGraph()
        run_projections(state, kb, cg)
        prefix = str(DATA[p.id]) + "_"
    return state, per, cg, prefix


def _unhashed(graph, config):
    """The graph with the configuration hash replaced: a switched-off domain changes the hash."""
    h = config_hash(config)
    def fix(t):
        if isinstance(t, URIRef) and h in t:
            return URIRef(t.replace(h, "HASH"))
        if isinstance(t, Literal) and h in t:
            return Literal(str(t).replace(h, "HASH"), lang=t.language, datatype=t.datatype)
        return t
    out = Graph()
    for triple in graph:
        out.add(tuple(fix(t) for t in triple))
    return out


def _dangling(cg, prefix):
    typed = set(cg.subjects(RDF.type, None))
    return {o for o in cg.objects() if isinstance(o, URIRef) and str(o).startswith(prefix)} - typed


@pytest.fixture(scope="module")
def full_runs():
    return {a: _run(a, FULL) for a in ARCHETYPES}


def test_the_hash_is_unchanged_with_every_domain_on():
    assert config_hash(DEFAULT_GEN_CONFIG) == config_hash(
        dataclasses.replace(DEFAULT_GEN_CONFIG, domains_off=()))
    assert config_hash(DEFAULT_GEN_CONFIG) != config_hash(
        dataclasses.replace(DEFAULT_GEN_CONFIG, domains_off=("hobbies",)))


def test_only_optional_domains_can_be_switched_off():
    with pytest.raises(ValueError, match="housing"):
        active_domains(dataclasses.replace(DEFAULT_GEN_CONFIG, domains_off=("housing",)))


@pytest.mark.parametrize("domain", OPTIONAL_DOMAINS)
@pytest.mark.parametrize("archetype", ARCHETYPES)
def test_switching_a_domain_off_changes_no_other_domain(domain, archetype, full_runs):
    state_on, per_on, cg_on, prefix = full_runs[archetype]
    off = dataclasses.replace(FULL, domains_off=(domain,))
    state_off, per_off, cg_off, _ = _run(archetype, off)
    assert domain not in per_off
    for name, res in per_off.items():
        for part in ("observed", "private", "annotations"):
            assert isomorphic(_unhashed(getattr(res, part), off),
                              _unhashed(getattr(per_on[name], part), FULL)), \
                f"switching {domain} off changes the {part} output of {name}"
    for f in dataclasses.fields(state_on.backbone):
        if f.name not in ("contributed_places", "domain_plans"):
            assert getattr(state_off.backbone, f.name) == getattr(state_on.backbone, f.name), f.name
    assert dict(state_off.backbone.contributed_places).get(domain) is None
    assert dict(state_off.backbone.domain_plans).get(domain) is None
    assert _dangling(cg_off, prefix) <= _dangling(cg_on, prefix), \
        f"switching {domain} off leaves links to nodes only it described"


@pytest.mark.parametrize("archetype", ["parent_caregiver"])
def test_a_domain_with_hooks_can_be_switched_off(archetype, monkeypatch):
    """The test-only toy domain builds its own plan and contributes a place; switching it
    off changes no other domain and leaves no link behind."""
    toy_domain.install(monkeypatch)
    state_on, per_on, cg_on, prefix = _run(archetype, FULL)
    assert dict(state_on.backbone.domain_plans).get("toy") and dict(state_on.backbone.contributed_places).get("toy")
    off = dataclasses.replace(FULL, domains_off=("toy",))
    state_off, per_off, cg_off, _ = _run(archetype, off)
    assert "toy" not in per_off and "toy" not in dict(state_off.backbone.domain_plans)
    for name, result in per_off.items():
        for g_on, g_off in zip(per_on[name], result):
            assert isomorphic(_unhashed(g_on, FULL), _unhashed(g_off, off)), name
    assert _dangling(cg_off, prefix) <= _dangling(cg_on, prefix)
