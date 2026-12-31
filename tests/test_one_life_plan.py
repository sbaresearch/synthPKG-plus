"""The generator builds the life plan once, in the state, and every domain reads that copy.

Finance, contacts, lifestyle and communication used to rebuild the plan from the persona; a
rebuilt copy without the narrative made a single persona receive housekeeping money from a
spouse (7fe923f). Now the state passes its plan down, and rebuilding is left only to callers
that run before any state exists (the narrative writer and the persona facts).
"""
from __future__ import annotations

import os
from unittest.mock import patch

import pytest
from rdflib import ConjunctiveGraph

from privpkg.config.generation_config import DEFAULT_GEN_CONFIG
from privpkg.config.locale_config import get_locale
from privpkg.generator import phases
from privpkg.generator.main import _build_narrative
from privpkg.generator.personas import PersonaFactory
from privpkg.namespaces import persona_scope
from privpkg.projections import BackgroundKnowledge, build_generator_state, run_projections


@pytest.mark.parametrize("archetype", ["parent_caregiver", "retiree", "student", "frequent_traveler"])
def test_a_full_run_builds_the_life_plan_once(archetype):
    with patch.dict(os.environ, {"SYNTHPKG_ALLOW_NO_OSM": "1"}), patch(
            "privpkg.generator.personas._osm_grounded_locations", return_value=(None, None, {})):
        persona = PersonaFactory(seed=42, locale_config=get_locale("AT"),
                                 generation_config=DEFAULT_GEN_CONFIG).generate(archetype)
    with persona_scope(persona):
        narrative = _build_narrative(persona, None, None)
        calls = []
        real = phases.build_life_plan

        def counted(*args, **kwargs):
            calls.append(1)
            return real(*args, **kwargs)

        with patch.object(phases, "build_life_plan", counted):
            state = build_generator_state(persona, narrative, sensor_days=2)
            run_projections(state, BackgroundKnowledge(persona.locale_config,
                                                       persona.generation_config),
                            ConjunctiveGraph())
    assert len(calls) == 1, f"the life plan was built {len(calls)} times"
