"""Contribution hooks add to the backbone without changing what is there."""
from __future__ import annotations

import dataclasses
import os
from unittest.mock import patch

import pytest

from privpkg.config.generation_config import DEFAULT_GEN_CONFIG
from privpkg.config.locale_config import get_locale
from privpkg.contributions import (ContributionError, collect_places, contributed,
                                   contributed_place, own_plan)
from privpkg.generator.main import _build_narrative
from privpkg.generator.personas import PersonaFactory
from privpkg.generator.places import PlaceRef
from privpkg.namespaces import DATA, persona_scope
from privpkg.projections import build_generator_state

from tests import toy_domain


def _persona(items):
    timeline = dict(DEFAULT_GEN_CONFIG.timeline, toy_plans=[{"items": list(items)}])
    config = dataclasses.replace(DEFAULT_GEN_CONFIG, timeline=timeline)
    with patch.dict(os.environ, {"SYNTHPKG_ALLOW_NO_OSM": "1"}), patch(
            "privpkg.generator.personas._osm_grounded_locations", return_value=(None, None, {})):
        return PersonaFactory(seed=42, locale_config=get_locale("AT"),
                              generation_config=config).generate("remote_employee")


def _state(p):
    with persona_scope(p):
        return build_generator_state(p, _build_narrative(p, None, None), sensor_days=2)


def test_a_domain_plan_and_contribution_leave_the_registry_unchanged(monkeypatch):
    toy_domain.install(monkeypatch)
    with_toy, without = _state(_persona(["Kite"])), _state(_persona([]))
    assert [x.name for x in own_plan(with_toy.backbone, "toy")] == ["Kite"]
    assert own_plan(without.backbone, "toy") == ()
    shop, = contributed(with_toy.backbone, "toy")
    assert shop.key == "toy_shop" and shop.place_type == "toy_shop"
    assert contributed(without.backbone, "toy") == ()
    assert with_toy.backbone.places == without.backbone.places


def _hooked(hook):
    return patch("privpkg.contributions.place_hook",
                 side_effect=lambda d: hook if d == "toy" else None)


def test_a_place_outside_the_domain_namespace_is_refused():
    p = _persona(["Kite"])
    rogue = PlaceRef("home_city", DATA[f"{p.id}_location_home_city"], "Elsewhere", "home")
    with _hooked(lambda **_: [rogue]), pytest.raises(ContributionError, match="namespace"):
        collect_places(p, None, (), ["toy"])


def test_a_place_contributed_twice_is_refused():
    p = _persona(["Kite"])
    twice = [contributed_place(p, "toy", "shop", "A", "toy_shop")] * 2
    with _hooked(lambda **_: twice), pytest.raises(ContributionError, match="twice"):
        collect_places(p, None, (), ["toy"])
