"""A personal pursuit may continue outside any association."""
from privpkg.namespaces import PRIVPKG as SP
from .periods import graphs, period


#: Backbone fields this projection reads. tests/test_declared_reads.py hands it only these,
#: and generator/instantiation.py derives BACKBONE_CONSUMERS from them.
READS = ('life_plan',)


def project(state, kb):
    out = graphs()
    for i, item in enumerate(state.backbone.life_plan.hobbies):
        period(out.observed, state.persona, f"hobby_{i}", SP.HobbyPeriod, "hobby",
               item.start_date, item.end_date, item.name)
    return out
