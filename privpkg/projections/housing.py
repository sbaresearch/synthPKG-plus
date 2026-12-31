"""A residence identifies a dwelling regardless of its tenure."""
from rdflib import Literal, RDF
from privpkg.generator.phases import emit_housing
from privpkg.namespaces import PRIVPKG as SP, SCHEMA as S
from .periods import graphs, period, residence_asset


#: Backbone fields this projection reads. tests/test_declared_reads.py hands it only these,
#: and generator/instantiation.py derives BACKBONE_CONSUMERS from them.
READS = ('life_plan',)


def project(state, kb):
    out = graphs()
    p, plan = state.persona, state.backbone.life_plan
    g = out.observed
    emit_housing(g, p, plan)
    for i, home in enumerate(plan.housing_phases):
        node = period(g, p, f"housing_{i}", SP.HousingPhase, "residence",
                      home.start_date, home.end_date)
        dwelling = residence_asset(p, i)
        g.add((dwelling, RDF.type, S.House))
        g.add((dwelling, S.addressLocality, Literal(home.city, lang="en")))
        g.add((node, SP.asset, dwelling))
    return out
