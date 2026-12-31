"""Contacts projection: FOAF persons and social layers from the registry."""
from __future__ import annotations

from rdflib import Graph

from privpkg.generator.contacts import add_contacts

from .state import BackgroundKnowledge, GeneratorState, ProjectionResult, pin_ambient_rng


#: Backbone fields this projection reads. tests/test_declared_reads.py hands it only these,
#: and generator/instantiation.py derives BACKBONE_CONSUMERS from them.
READS = ('life_plan', 'policy', 'timeline')


def project(state: GeneratorState, kb: BackgroundKnowledge) -> ProjectionResult:
    pin_ambient_rng(state.seed)
    obs, priv, ann = Graph(), Graph(), Graph()
    # add_contacts deterministically rebuilds the same registry recorded in
    # state.registry (same persona, narrative, timeline); its return value is
    # intentionally ignored here — projections consume the registry via state.
    add_contacts(obs, state.persona, state.narrative_for("contacts"),
                 timeline=state.backbone.timeline,
                 contact_attention=state.backbone.policy.contact_attention, plan=state.backbone.life_plan)
    return ProjectionResult(obs, priv, ann)
