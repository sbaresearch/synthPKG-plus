"""Life sections of the persona card: the dated periods and transitions of the extra domains (GET /persona/<id>/card, ``life``).

One section per kind of period (employment, housing, education, family, hobbies, clubs, assets, retirement); a transition
(job change, move, start of a job, retirement) is listed in the section of the period it affects.
"""
from __future__ import annotations

from rdflib import RDF, URIRef

from viewer.graph import GraphStore
from viewer.timeline import PRIVPKG, SCHEMA, _first, _title, _words

# period kind -> card section title (order = display order)
SECTIONS = {"job": "Employment", "residence": "Housing and moves", "study": "Education", "care": "Family and caregiving",
            "hobby": "Hobbies and leisure", "club": "Clubs and associations", "ownership": "Assets owned",
            "retirement": "Retirement"}
_DETAIL = (("roleWorkMode", SCHEMA), ("workplace", PRIVPKG), ("housingTenure", PRIVPKG), ("educationLevel", PRIVPKG),
           ("provider", SCHEMA), ("childBirthYear", PRIVPKG))


def _row(graphs, s, types, transitions) -> dict:
    detail = [str(v) for name, ns in _DETAIL if (v := _first(graphs, s, ns[name])) is not None]
    detail += [f"{_words(kind)} on {day}" for day, kind in sorted(transitions.get(s, []))]
    return {"label": _title(graphs, s, types) or _words(_first(graphs, s, PRIVPKG.kind) or "period"),
            "start": (_first(graphs, s, SCHEMA.startDate) or "")[:10], "end": (_first(graphs, s, SCHEMA.endDate) or "")[:10] or None,
            "detail": " · ".join(detail) or None}


def life_sections(store: GraphStore, pid: str) -> list[dict]:
    graphs = store.graphs
    subjects = {s: {t for g in graphs.values() for t in g.objects(s, RDF.type)} for s in store.persona_subjects(pid)}
    transitions: dict[URIRef, list] = {}
    for s, types in subjects.items():
        if PRIVPKG.Transition in types:
            period, day = _first(graphs, s, PRIVPKG.affectedPeriod), (_first(graphs, s, PRIVPKG.lifeEventDate) or "")[:10]
            if period:
                transitions.setdefault(URIRef(period), []).append((day, _first(graphs, s, PRIVPKG.kind) or "change"))
    rows: dict[str, list] = {kind: [] for kind in SECTIONS}
    for s, types in subjects.items():
        kind = _first(graphs, s, PRIVPKG.kind) if PRIVPKG.Period in types else None
        if kind in rows:
            rows[kind].append(_row(graphs, s, types, transitions))
    return [{"title": SECTIONS[k], "rows": sorted(r, key=lambda x: (x["start"], x["label"]))} for k, r in rows.items() if r]
