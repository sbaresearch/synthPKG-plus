"""Study programmes retain their identifiers even when dates overlap."""
from rdflib import Literal
from privpkg.generator.phases import emit_education
from privpkg.namespaces import PRIVPKG as SP, SCHEMA as S
from .periods import agent, graphs, period


#: Backbone fields this projection reads. tests/test_declared_reads.py hands it only these,
#: and generator/instantiation.py derives BACKBONE_CONSUMERS from them.
READS = ('life_plan', 'places')


def project(state, kb):
    out = graphs()
    p, plan = state.persona, state.backbone.life_plan
    emit_education(out.observed, p, plan)
    for i, study in enumerate(plan.education_phases):
        node = period(out.observed, p, f"edu_{i}", SP.EducationPhase, "study",
                      study.start_date, study.end_date, study.field or study.level)
        # A fictional study centre fills an otherwise unspecified provider.
        provider = study.institution or f"{p.city} Study Centre"
        if not study.institution:
            out.observed.add((node, S.provider, Literal(provider, lang="en")))
        org = agent(out.observed, node, provider)
        from privpkg.generator.venues import campus
        site = campus(state.backbone.places, i)
        if site:
            out.observed.add((org, S.location, site.iri))
            out.observed.add((node, S.location, site.iri))
    return out
