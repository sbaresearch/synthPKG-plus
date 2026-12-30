"""PKG-6x4 -> v1.0 viewer collection: one persona folder per person from ``longNN/<planner>/<version>.nq``.

The v1.0 viewer reads a collection ``<group>/<persona>/{observed_pkg,private_truth}.ttl`` (+ a shared
``<group>/background_kg.ttl``), a ``source_projection.ttl`` sidecar that attributes every subject and
predicate to a domain, ``persona_card.ttl`` and ``persona.nq`` (benchmark annotations). This module cuts
those files out of the released N-Quads; the viewer itself is unchanged. The people shown are the LLM-assisted
planning variant, after refinement (``VARIANT``). Domains come from ``privpkg.domains``.
"""
from __future__ import annotations

import shutil
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from rdflib import FOAF, RDF, Dataset, Graph, Literal, Namespace, URIRef

from privpkg.card import CARD_NAME, write_card
from privpkg.domains import PERIOD_DOMAINS
from privpkg.namespaces import LLMP, NAMED_GRAPHS, PRIVPKG
from privpkg.provenance import EMITTED_BY, SIDECAR_NAME, SOURCE_PROJECTION, _lit
from privpkg.turtle import serialize_turtle

VARIANT = {"planner": "LLM", "version": "after", "label": "LLM-assisted planning, after refinement"}
SPAN = ("2024-01-01", "2026-12-31")
ZIP_NAME = "PKG-6x4-coordinated.zip"
PORTRAIT_NAME = "persona_portrait.jpg"
SCHEMA_NS = Namespace("https://schema.org/")
SYN = "https://w3id.org/synthpkg/"
LLMP_NS = str(LLMP)
VISIT_DOMAIN = {"commute_depart": "commute", "commute_arrive": "commute", "commute_return": "commute",
                "travel_depart": "travel", "travel_arrive": "travel", "scheduled_activity": "calendar"}
# class local name -> domain (first class found wins; Period/Event/Activity/LocationVisit are handled in _domain)
CLASS_DOMAIN = {
    "Observation": "sensors", "Sensor": "sensors", "Platform": "sensors",
    "Thread": "communication", "EmailMessage": "communication", "CallEvent": "communication",
    "Transaction": "finance", "Order": "finance", "UtilityBill": "finance", "Payment": "finance",
    "Merchant": "finance", "LoanFact": "finance", "SalaryFact": "finance",
    "Trip": "travel", "LodgingReservation": "travel", "ReservationPackage": "travel",
    "SickLeave": "health", "ConditionPhase": "health", "Condition": "health", "Medication": "health",
    "MedicationKnowledge": "health", "MedicalClinic": "health", "Physician": "health",
    "PersonalRelationship": "contacts", "Person": "contacts", "RelationshipStatus": "contacts",
    "EducationPhase": "education", "RequiredTutorial": "education",
    "HousingPhase": "housing", "House": "housing", "Ownership": "asset_ownership",
    "EmployeeRole": "work", "Occupation": "work", "Project": "work", "DigitalDocument": "work",
    "Visa": "travel", "Place": "lifestyle", "DietaryPreference": "lifestyle", "EntertainmentPreference": "lifestyle",
    "ReligiousAffiliation": "lifestyle", "LifePhase": "lifestyle",
}


def _short(iri) -> str:
    return str(iri).rsplit("/", 1)[-1].rsplit("#", 1)[-1]


def open_nq(source: Path, person: str, planner: str, version: str):
    """Binary stream of ``<person>/<planner>/<version>.nq`` from a folder, or from the coordinated zip."""
    source = Path(source)
    rel = f"{person}/{planner}/{version}.nq"
    if (source / rel).is_file():
        return open(source / rel, "rb")
    zpath = source / ZIP_NAME if source.is_dir() else source
    if zpath.is_file():
        return zipfile.ZipFile(zpath).open(rel)
    raise FileNotFoundError(f"{rel} not found under {source}")


def people_ids(source: Path) -> list[str]:
    source = Path(source)
    names = set()
    zpath = source / ZIP_NAME if source.is_dir() else source
    if source.is_dir():
        names |= {p.name for p in source.glob("long[0-9][0-9]") if p.is_dir()}
    if zpath.is_file():
        names |= {n.split("/")[0] for n in zipfile.ZipFile(zpath).namelist() if n.startswith("long") and n.endswith(".nq")}
    if not names:
        raise FileNotFoundError(f"no longNN people under {source}")
    return sorted(names)


def _domain(types: set[str], props: dict[str, list[str]], period_kind: dict[str, str], objs: dict) -> str | None:
    """Domain of one subject from its classes and properties (None: not a domain record)."""
    if "LLMPersona" in types:   # the persona is the centre, not a domain record
        return None
    if "LocationVisit" in types:
        return VISIT_DOMAIN.get(props.get("visitPurpose", [""])[0], "lifestyle")
    if "Period" in types and props.get("kind"):
        return PERIOD_DOMAINS.get(props["kind"][0])
    if "Transition" in types:
        ap = (objs.get("affectedPeriod") or [None])[0]
        return PERIOD_DOMAINS.get(period_kind.get(ap, ""))
    if "LifeEvent" in types:   # not a Transition: e.g. a condition onset
        return "health" if "condition" in props.get("lifeEventType", [""])[0] else "lifestyle"
    if "Activity" in types:
        return "commute" if props.get("kind", [""])[0] == "commute" else "work"
    if "Event" in types:
        return "work" if props.get("eventCategory", [""])[0] == "work" else "calendar"
    if "Transaction" in types and props.get("refillDate"):
        return "health"
    for t in sorted(types):
        if t in CLASS_DOMAIN:
            return CLASS_DOMAIN[t]
    if any(t in {"TraitAssessment", "Goal", "Need", "PreferenceStatement", "BehaviourConstraint"} for t in types):
        return "core"
    return None


def source_projection(graphs: dict[str, Graph]) -> Graph:
    """Sidecar attributing subjects (by class) and predicates (when one domain only) to a domain."""
    types: dict = defaultdict(set)
    props: dict = defaultdict(lambda: defaultdict(list))
    objs: dict = defaultdict(lambda: defaultdict(list))
    for g in graphs.values():
        for s, p, o in g:
            if p == RDF.type:
                types[s].add(_short(o))
            elif isinstance(o, Literal):
                props[s][_short(p)].append(str(o))
            else:
                objs[s][_short(p)].append(o)
                props[s][_short(p)].append(_short(o))
    kinds = {s: p["kind"][0] for s, p in props.items() if "Period" in types[s] and p.get("kind")}
    dom = {s: d for s in types if (d := _domain(types[s], props[s], kinds, objs[s])) is not None}
    persona = {s for s, t in types.items() if "LLMPersona" in t}
    by_pred: dict = defaultdict(Counter)
    from_persona: set = set()
    for g in graphs.values():
        for s, p, o in g:
            if p == RDF.type:
                continue
            d = dom.get(s) or (dom.get(o) if s in persona else None)
            if d:
                by_pred[p][d] += 1
                if s in persona:
                    from_persona.add(p)
    prov = Graph()
    for s, d in dom.items():
        prov.add((s, SOURCE_PROJECTION, _lit(d)))
    for p, c in by_pred.items():
        if len(c) == 1 or p in from_persona:   # a persona link goes to the domain most of its targets belong to
            prov.add((p, EMITTED_BY, _lit(c.most_common(1)[0][0])))
    return prov


def link_portrait(*graphs: Graph, persona: URIRef) -> None:
    """The persona -> portrait file link the generator writes (llmp_persona.add_portrait_link), for the web-size jpg."""
    img = URIRef(f"{persona}_portrait")
    for g in graphs:
        g.add((persona, FOAF.img, img))
        g.add((img, RDF.type, FOAF.Image))
        g.add((img, SCHEMA_NS.contentUrl, Literal(PORTRAIT_NAME)))
        g.add((img, SCHEMA_NS.encodingFormat, Literal("image/jpeg")))


def add_geo(graphs: dict[str, Graph], persona: URIRef, cc: str) -> None:
    """schema:geo for every Place from the committed geocode cache (approximate; see viewer/geocode.py)."""
    from viewer import geocode
    cache = geocode.load()
    me = str(persona)
    home_city = next((str(c) for g in graphs.values() for c in g.objects(URIRef(me + "_location_home_city_home0"), SCHEMA_NS.addressLocality)), None)
    for g in graphs.values():
        for place in list(g.subjects(RDF.type, SCHEMA_NS.Place)):
            city = str(g.value(place, SCHEMA_NS.addressLocality) or home_city or "")
            name = g.value(place, SCHEMA_NS.name)
            xy = geocode.locate(cache, str(place), str(name) if name else None, city, cc)
            if xy is None:
                continue
            node = URIRef(f"{place}_geo")
            g.add((place, SCHEMA_NS.geo, node))
            g.add((node, RDF.type, SCHEMA_NS.GeoCoordinates))
            g.add((node, SCHEMA_NS.latitude, Literal(round(xy[0], 5))))
            g.add((node, SCHEMA_NS.longitude, Literal(round(xy[1], 5))))


def _write(path: Path, g: Graph) -> None:
    path.write_bytes(serialize_turtle(g).encode("utf-8"))


def build_person(source: Path, person: str, out_root: Path, portraits: Path | None = None,
                 planner: str = VARIANT["planner"], version: str = VARIANT["version"]) -> str:
    """Write the collection folder of one person under ``out_root``; returns the group folder name."""
    ds = Dataset()
    with open_nq(source, person, planner, version) as fh:
        ds.parse(fh, format="nquads")
    graphs = {name: Graph() for name in ("observed_pkg", "private_truth", "background_kg")}
    annotations = Graph()
    for s, p, o, c in ds.quads((None, None, None, None)):
        name = _short(c)
        if name in graphs:
            graphs[name].add((s, p, o))
        elif name == "benchmark_annotations":
            annotations.add((s, p, o))
    persona = next(s for s in graphs["private_truth"].subjects(RDF.type, LLMP.LLMPersona)
                   if str(s).endswith("/" + person))
    group = str(persona).rsplit("/", 2)[-2]
    add_geo(graphs, persona, group[:2])
    if portraits is not None and (portraits / f"{person}.jpg").is_file():
        link_portrait(graphs["observed_pkg"], graphs["private_truth"], persona=persona)
    gdir, pdir = out_root / group, out_root / group / person
    pdir.mkdir(parents=True, exist_ok=True)
    _write(gdir / "background_kg.ttl", graphs["background_kg"])
    _write(pdir / "observed_pkg.ttl", graphs["observed_pkg"])
    _write(pdir / "private_truth.ttl", graphs["private_truth"])
    _write(pdir / SIDECAR_NAME, source_projection(graphs))
    write_card(pdir, graphs["private_truth"], persona, observed=graphs["observed_pkg"])
    if len(annotations):
        graph_iri = URIRef(NAMED_GRAPHS["benchmark_annotations"])
        out = Dataset()
        for t in annotations:
            out.add((*t, graph_iri))
        (pdir / "persona.nq").write_bytes(out.serialize(format="nquads").encode("utf-8"))
    if portraits is not None and (portraits / f"{person}.jpg").is_file():
        shutil.copy2(portraits / f"{person}.jpg", pdir / PORTRAIT_NAME)
    return group


def build_collection(source: Path, out_root: Path, portraits: Path | None = None) -> list[str]:
    """The six people as one collection folder the v1.0 viewer opens; returns the group folders."""
    return [build_person(source, p, out_root, portraits) for p in people_ids(source)]


if __name__ == "__main__":   # python -m viewer.pkg6x4 data/PKG-6x4 out/pkg6x4 [assets/portraits]
    import sys
    if not 3 <= len(sys.argv) <= 4:
        sys.exit("usage: python -m viewer.pkg6x4 <PKG-6x4 folder> <collection folder> [portraits folder]")
    print("\n".join(build_collection(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]) if len(sys.argv) > 3 else None)))
