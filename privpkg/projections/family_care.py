"""Dependent-care periods in the private graph of the standard profile."""
from rdflib import RDF
from rdflib.namespace import FOAF
from privpkg.generator.phases import emit_parental_status
from privpkg.namespaces import DATA, PRIVPKG as SP
from .periods import graphs, period


#: Backbone fields this projection reads. tests/test_declared_reads.py hands it only these,
#: and generator/instantiation.py derives BACKBONE_CONSUMERS from them.
READS = ('life_plan',)


def project(state, kb):
    out = graphs()
    p, plan = state.persona, state.backbone.life_plan
    g = out.private
    emit_parental_status(g, p, plan)
    children = [c["uri"] for c in state.registry
                if c.get("role", "").lower() in {"child", "daughter", "son"}]
    for i, care in enumerate(plan.parental_periods):
        node = period(g, p, f"parent_{i}", SP.CareArrangement, "care",
                      care.start_date, care.end_date)
        g.add((node, RDF.type, SP.Parenting))
        # Never guess a matching contact from a name or overwrite a public role.
        child = (children[0] if len(children) == len(plan.parental_periods) == 1
                 else DATA[f"{p.id}_dependent_{i}"])
        g.add((child, RDF.type, FOAF.Person))
        g.add((node, SP.dependent, child))
    return out
