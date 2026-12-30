"""Common RDF pattern for the dated life-domain projections."""
from rdflib import Graph, Literal, RDF

from privpkg.generator.iri import org_iri
from privpkg.namespaces import DATA, PRIVPKG as SP, SCHEMA as S
from .state import ProjectionResult


def graphs():
    return ProjectionResult(Graph(), Graph(), Graph())


def period(graph, persona, suffix, cls, kind, start, end=None, name=None):
    if end is not None and end < start:
        raise ValueError(f"{suffix}: period ends before it starts")
    node = DATA[f"{persona.id}_{suffix}"]
    graph.add((node, RDF.type, SP.Period))
    graph.add((node, RDF.type, cls))
    graph.add((node, SP.kind, Literal(kind)))
    graph.add((node, SP.owner, DATA[persona.id]))
    graph.add((node, S.startDate, Literal(start)))
    if end:
        graph.add((node, S.endDate, Literal(end)))
    if name:
        graph.add((node, S.name, Literal(name)))
    return node


def agent(graph, node, name):
    org = org_iri(name)
    graph.add((org, RDF.type, S.Organization))
    graph.add((org, S.name, Literal(name, lang="en")))
    graph.add((node, SP.agent, org))
    return org


def residence_asset(persona, index):
    return DATA[f"{persona.id}_dwelling_{index}"]
