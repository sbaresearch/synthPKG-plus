"""Each projection reads exactly the backbone fields it declares in READS.

A projection receives a backbone that refuses every undeclared field, so a new read fails
here until it is declared; a declared field no run reads fails too, so the declarations stay
tight. The declarations feed BACKBONE_CONSUMERS in the configuration description.
"""
from __future__ import annotations

import dataclasses
import os
from unittest.mock import patch

import pytest

from privpkg.config.generation_config import DEFAULT_GEN_CONFIG
from privpkg.config.locale_config import get_locale
from privpkg.domains import DOMAIN_NAMES, declared_reads
from privpkg.generator.main import _build_narrative
from privpkg.generator.personas import ARCHETYPES, PersonaFactory
from privpkg.namespaces import persona_scope
from privpkg.projections import PROJECTIONS, BackgroundKnowledge, build_generator_state


class UndeclaredRead(AssertionError):
    pass


class Guarded:
    """A backbone view that serves only the allowed fields and records what was read."""

    def __init__(self, backbone, allowed, seen, domain):
        object.__setattr__(self, "_b", backbone)
        object.__setattr__(self, "_allowed", frozenset(allowed))
        object.__setattr__(self, "_seen", seen)
        object.__setattr__(self, "_domain", domain)

    def __getattr__(self, name):
        if name not in self._allowed:
            raise UndeclaredRead(f"{self._domain} reads backbone.{name} but does not declare it")
        self._seen.add(name)
        return getattr(self._b, name)


@pytest.fixture(scope="module")
def states():
    out = []
    for locale in ("AT", "DE"):
        for archetype in ARCHETYPES:
            with patch.dict(os.environ, {"SYNTHPKG_ALLOW_NO_OSM": "1"}), patch(
                    "privpkg.generator.personas._osm_grounded_locations",
                    return_value=(None, None, {})):
                p = PersonaFactory(seed=42, locale_config=get_locale(locale),
                                   generation_config=DEFAULT_GEN_CONFIG).generate(archetype)
            for skeleton in (True, False):
                with persona_scope(p):
                    out.append((p, build_generator_state(p, _build_narrative(p, None, None),
                                                         sensor_days=2, skeleton=skeleton)))
    return out


def test_every_projection_declares_its_reads():
    assert set(declared_reads()) == {"core", *DOMAIN_NAMES}


@pytest.mark.parametrize("domain", ["core", *DOMAIN_NAMES])
def test_a_projection_reads_only_what_it_declares(domain, states):
    allowed = declared_reads()[domain]
    seen = set()
    for p, state in states:
        with persona_scope(p):
            guarded = dataclasses.replace(state, backbone=Guarded(state.backbone, allowed, seen, domain))
            PROJECTIONS[domain](guarded, BackgroundKnowledge(p.locale_config, p.generation_config))
    unused = sorted(set(allowed) - seen)
    assert not unused, f"{domain} declares {unused} but never reads them"
