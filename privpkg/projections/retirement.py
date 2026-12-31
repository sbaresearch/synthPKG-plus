"""Link pension entries to the retirement period without creating duplicate payments."""
from rdflib import Literal, RDF
from privpkg.generator.finance import income_schedule
from privpkg.namespaces import DATA, PRIVPKG as SP, SCHEMA as S
from .periods import graphs, period


#: Backbone fields this projection reads. tests/test_declared_reads.py hands it only these,
#: and generator/instantiation.py derives BACKBONE_CONSUMERS from them.
READS = ('life_plan',)


def project(state, kb):
    out = graphs()
    p, g = state.persona, out.observed
    if state.backbone.life_plan.life_stage != "retired":
        return out
    # The start here is the first day of modelled retirement in this window.
    first = kb.generation_config.timeline_anchor
    node = period(g, p, "retirement", SP.RetirementPeriod, "retirement", first)
    fund = DATA[f"{p.id}_pension_provider"]
    for i, item in enumerate(income_schedule(p, state.narrative, plan=state.backbone.life_plan)):
        if item["category"] != "pension" or item["date"] < first:
            continue
        # Both projections use the same deterministic, ordered income schedule.
        tx = DATA[f"{p.id}_income_{i}"]
        g.add((fund, RDF.type, S.Organization))
        g.add((node, SP.agent, fund))
        g.add((tx, RDF.type, SP.Payment))
        g.add((tx, SP.kind, Literal("pension")))
        g.add((tx, SP.period, node))
        g.add((tx, S.sender, fund))
        g.add((tx, S.recipient, DATA[p.id]))
    return out
