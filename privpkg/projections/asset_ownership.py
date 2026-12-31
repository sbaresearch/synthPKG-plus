"""Owner occupation establishes ownership, moving out does not establish a sale."""
from rdflib import RDF
from privpkg.namespaces import PRIVPKG as SP, SCHEMA as S
from .periods import graphs, period, residence_asset


#: Backbone fields this projection reads. tests/test_declared_reads.py hands it only these,
#: and generator/instantiation.py derives BACKBONE_CONSUMERS from them.
READS = ('life_plan',)


def project(state, kb):
    out = graphs()
    p, g = state.persona, out.observed
    for i, home in enumerate(state.backbone.life_plan.housing_phases):
        if home.tenure not in {"owned", "owner"}:
            continue
        node = period(g, p, f"title_{i}", SP.Ownership, "ownership", home.start_date)
        dwelling = residence_asset(p, i)
        g.add((dwelling, RDF.type, S.House))
        g.add((node, SP.asset, dwelling))
    return out
