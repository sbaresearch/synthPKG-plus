"""Explicit leisure memberships only. Never infer them from preferences."""
from privpkg.namespaces import PRIVPKG as SP
from .periods import agent, graphs, period


#: Backbone fields this projection reads. tests/test_declared_reads.py hands it only these,
#: and generator/instantiation.py derives BACKBONE_CONSUMERS from them.
READS = ('life_plan',)


def project(state, kb):
    out = graphs()
    for i, item in enumerate(state.backbone.life_plan.memberships):
        node = period(out.observed, state.persona, f"membership_{i}", SP.ClubMembership,
                      "club", item.start_date, item.end_date, item.name)
        agent(out.observed, node, item.name)
    return out
