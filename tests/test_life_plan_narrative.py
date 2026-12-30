"""A life-plan override in the narrative reaches every domain, not only the core and contacts.

An LLM narrative can override the rule-based life plan (relationship status, partner, children,
moves). Finance and communication used to rebuild the plan without the narrative, so a persona the
narrative made single still received monthly housekeeping money from the rule-made spouse, while the
core recorded ``single`` and contacts had no spouse. Template narratives carry no plan, so offline
output is unchanged by the fix; this test injects the override an LLM narrative can make.
"""
from __future__ import annotations

import os
from unittest.mock import patch

import pytest
from rdflib import Literal

from privpkg.config.generation_config import DEFAULT_GEN_CONFIG
from privpkg.config.locale_config import get_locale
from privpkg.generator.communication import _persona_subject_facts
from privpkg.generator.contacts import household_roles
from privpkg.generator.finance import household, income_schedule
from privpkg.generator.main import _build_narrative
from privpkg.generator.personas import PersonaFactory
from privpkg.generator.phases import build_life_plan
from privpkg.namespaces import PRIVPKG, persona_scope
from privpkg.projections import PROJECTIONS, BackgroundKnowledge, build_generator_state

PARTNERED = ("married", "partnered", "civil_partnership")


def _persona():
    # A frequent traveller whose rule-based plan has a spouse (asserted below, so a change in
    # persona generation fails loudly instead of making the test vacuous).
    with patch.dict(os.environ, {"SYNTHPKG_ALLOW_NO_OSM": "1"}), patch(
            "privpkg.generator.personas._osm_grounded_locations", return_value=(None, None, {})):
        return PersonaFactory(seed=42, locale_config=get_locale("AT"),
                              generation_config=DEFAULT_GEN_CONFIG).generate("frequent_traveler")


def _single(narrative):
    """The narrative with the plan override an LLM narrative can carry."""
    plan = dict(getattr(narrative, "life_plan", None) or {}, relationship_status="single")
    object.__setattr__(narrative, "life_plan", plan)
    return narrative


@pytest.fixture(scope="module")
def single_run():
    persona = _persona()
    with persona_scope(persona):
        rules = build_life_plan(persona, None).relationship_windows
        assert rules and rules[0].status in PARTNERED, "precondition: the rules give this persona a partner"
        narrative = _single(_build_narrative(persona, None, None))
        state = build_generator_state(persona, narrative, sensor_days=3)
        kb = BackgroundKnowledge(locale_config=persona.locale_config,
                                 generation_config=persona.generation_config)
        res = {name: PROJECTIONS[name](state, kb) for name in ("core", "contacts", "finance")}
        yield persona, narrative, state, res


def test_the_override_reaches_the_shared_plan_and_the_core(single_run):
    _, _, state, res = single_run
    assert state.backbone.life_plan.relationship_windows[0].status == "single"
    values = {str(o) for g in res["core"] for o in g.objects(None, PRIVPKG["relationshipStatusValue"])}
    assert values == {"single"}


def test_finance_pays_no_partner_share_to_a_single_persona(single_run):
    persona, narrative, _, res = single_run
    with persona_scope(persona):
        assert not [x for x in income_schedule(persona, narrative) if x["category"] == "partner_share"]
    shares = [o for g in res["finance"] for o in g.objects()
              if isinstance(o, Literal) and str(o) == "partner_share"]
    assert not shares, f"{len(shares)} partner-share transactions for a single persona"


def test_household_agrees_across_domains(single_run):
    persona, narrative, state, _ = single_run
    with persona_scope(persona):
        partner_role, _, children = household_roles(persona, narrative)
        members, ages = household(persona, narrative)
    plan = state.backbone.life_plan
    has_partner = plan.relationship_windows[0].status in PARTNERED
    assert (partner_role is not None) == has_partner
    assert children == len(plan.parental_periods)
    child_weight = persona.generation_config.realism.get("household_child_weight", 0.6)
    assert members == pytest.approx(1 + int(has_partner) + child_weight * len(ages))


def test_email_subject_facts_follow_the_shared_plan(single_run):
    persona, narrative, state, _ = single_run
    housing = state.backbone.life_plan.housing_phases
    with persona_scope(persona):
        facts = _persona_subject_facts(persona, narrative)
    assert facts["owner"] == (bool(housing) and housing[0].tenure == "owned")


# A narrative move inside a single window used to split the graph between two homes: housing,
# lifestyle utilities and bill emails followed the new city while commute, shops and travel stayed
# at the persona's home. A single window now keeps one home; moves are history phases.
NEW_CITY = "Innsbruck"


@pytest.fixture(scope="module", params=[0, 1], ids=["move-at-start", "move-after-a-year"])
def moved_run(request):
    persona = _persona()
    with persona_scope(persona):
        narrative = _build_narrative(persona, None, None)
        plan = dict(getattr(narrative, "life_plan", None) or {},
                    moved_city={"year_offset": request.param, "city": NEW_CITY, "tenure": "rental"})
        object.__setattr__(narrative, "life_plan", plan)
        state = build_generator_state(persona, narrative, sensor_days=3)
        kb = BackgroundKnowledge(locale_config=persona.locale_config,
                                 generation_config=persona.generation_config)
        res = {name: PROJECTIONS[name](state, kb)
               for name in ("housing", "lifestyle", "communication", "commute")}
        yield persona, state, res


def test_a_narrative_move_keeps_one_home(moved_run):
    persona, state, _ = moved_run
    assert persona.home_city != NEW_CITY, "precondition: the move goes somewhere else"
    assert [h.city for h in state.backbone.life_plan.housing_phases] == [persona.home_city]


def test_no_domain_uses_the_narrative_city(moved_run):
    _, _, res = moved_run
    for name, graphs in res.items():
        hits = [o for g in graphs for o in g.objects() if NEW_CITY in str(o)]
        assert not hits, f"{name} uses {NEW_CITY} ({len(hits)} values) although the home is unchanged"
