"""The life plan is independent parts, and the backbone's event dates are one event plan."""
from __future__ import annotations

import dataclasses
import os
from unittest.mock import patch

import pytest

from privpkg.config.generation_config import DEFAULT_GEN_CONFIG
from privpkg.config.locale_config import get_locale
from privpkg.generator.event_plan import CoreEventPlan
from privpkg.generator.main import _build_narrative
from privpkg.generator.personas import PersonaFactory
from privpkg.generator.phases import (LifePlan, build_core_life_plan, build_leisure_plan,
                                      build_life_plan)
from privpkg.namespaces import persona_scope
from privpkg.projections import build_generator_state

ARCHETYPES = ["parent_caregiver", "retiree", "student", "academic_researcher"]


def _persona(archetype, config=DEFAULT_GEN_CONFIG):
    with patch.dict(os.environ, {"SYNTHPKG_ALLOW_NO_OSM": "1"}), patch(
            "privpkg.generator.personas._osm_grounded_locations", return_value=(None, None, {})):
        return PersonaFactory(seed=42, locale_config=get_locale("AT"),
                              generation_config=config).generate(archetype)


@pytest.mark.parametrize("archetype", ARCHETYPES)
def test_the_life_plan_is_its_parts(archetype):
    p = _persona(archetype)
    plan = build_life_plan(p)
    assert plan == LifePlan.from_parts(build_core_life_plan(p), build_leisure_plan(p))
    assert plan == LifePlan.from_parts(plan.core, plan.leisure)


@pytest.mark.parametrize("archetype", ARCHETYPES)
def test_optional_plans_do_not_move_the_core_plan(archetype):
    """Other leisure options change only the leisure part."""
    timeline = dict(DEFAULT_GEN_CONFIG.timeline, leisure_plans=[{"hobbies": ["Chess"]}])
    p = _persona(archetype)
    q = dataclasses.replace(p, generation_config=dataclasses.replace(
        p.generation_config, timeline=timeline))
    assert build_core_life_plan(p) == build_core_life_plan(q)
    assert [h.name for h in build_leisure_plan(q).hobbies] == ["Chess"]


@pytest.mark.parametrize("skeleton", [True, False])
def test_the_backbone_holds_one_event_plan(skeleton):
    p = _persona("parent_caregiver")
    with persona_scope(p):
        state = build_generator_state(p, _build_narrative(p, None, None), sensor_days=2,
                                      skeleton=skeleton)
    events = state.backbone.events
    assert isinstance(events, CoreEventPlan)
    for f in dataclasses.fields(CoreEventPlan):
        assert getattr(events, f.name) == getattr(state.backbone, f.name)
