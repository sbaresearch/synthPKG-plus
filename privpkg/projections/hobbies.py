"""A personal pursuit may continue outside any association."""
from privpkg.namespaces import PRIVPKG as SP
from .periods import graphs, period


def project(state, kb):
    out = graphs()
    for i, item in enumerate(state.backbone.life_plan.hobbies):
        period(out.observed, state.persona, f"hobby_{i}", SP.HobbyPeriod, "hobby",
               item.start_date, item.end_date, item.name)
    return out
