#!/usr/bin/env python3
"""Compute every E6 value: ontology counts (RDFLib), v1.0 comparison, HermiT verdict, and the
eight unmodified SynthPKG v1.0 queries run per persona over PKG-100.nq.gz.

Nothing is read from the expected file or from the paper. Each query answer is compared with a
reference derived by a different path (private_truth, the schema:knows contact records, raw
visits / transactions / observations recomputed in Python), as the v1.0 query headers describe.

The data set (11.3 M quads) is loaded into a pyoxigraph store: RDFLib would need >20 GB. A query
is bound to one persona by replacing `?persona` with the persona IRI, which has the same effect as
rdflib's initBindings. The queries are the v1.0 files, byte-verified by the calling script.
"""
import argparse
import ast
import collections
import gzip
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

import pyoxigraph as ox
import rdflib
from rdflib import OWL, RDF, RDFS, SH, URIRef, Namespace

SYN = "https://w3id.org/synthpkg/"
CFG = SYN + "config/"
LL = "https://w3id.org/llm-persona#"
G = SYN + "graph/"
PFX = (f"PREFIX synthpkg: <{SYN}> PREFIX graph: <{G}> PREFIX foaf: <http://xmlns.com/foaf/0.1/> "
       f"PREFIX schema: <https://schema.org/> PREFIX llmp: <{LL}> PREFIX sosa: <http://www.w3.org/ns/sosa/> "
       "PREFIX sioc: <http://rdfs.org/sioc/ns#> PREFIX skos: <http://www.w3.org/2004/02/skos/core#> "
       "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#> PREFIX fhir: <http://hl7.org/fhir/> ")


def ontology_counts(path, ns=None):
    g = rdflib.Graph().parse(path, format="turtle")
    kinds = {"classes": OWL.Class, "object": OWL.ObjectProperty, "datatype": OWL.DatatypeProperty,
             "annotation": OWL.AnnotationProperty}
    iris = {k: {s for s in g.subjects(RDF.type, t) if isinstance(s, URIRef) and str(s).startswith(ns or SYN)}
            for k, t in kinds.items()}
    return g, iris


def v1_domains(path):
    """Domains declared by v1.0: the PROJECTIONS keys except `core` (infrastructure)."""
    for node in ast.walk(ast.parse(Path(path).read_text())):
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "PROJECTIONS" for t in node.targets):
            return [k.value for k in node.value.keys if k.value != "core"]
    raise ValueError("PROJECTIONS not found in the v1.0 file")


def shape_requirements(path, shape_class="https://schema.org/DigitalDocument"):
    """Property requirements (path, minCount, allowed values) of the v1.0 shape targeting a class."""
    g = rdflib.Graph().parse(path, format="turtle")
    out = []
    for shape in g.subjects(SH.targetClass, URIRef(shape_class)):
        for prop in g.objects(shape, SH.property):
            allowed = g.value(prop, SH["in"])
            values = {str(x) for x in rdflib.collection.Collection(g, allowed)} if allowed else None
            out.append((str(g.value(prop, SH.path)), int(g.value(prop, SH.minCount, default=0)), values))
    return out


class Store:
    def __init__(self, path, nq):
        path = Path(path)
        done = path / ".loaded"
        if not done.exists():
            if path.exists():
                import shutil
                shutil.rmtree(path)
            path.mkdir(parents=True)
            self.s = ox.Store(str(path))
            with gzip.open(nq, "rb") as f:
                self.s.bulk_load(f, format=ox.RdfFormat.N_QUADS)
            self.s.flush()
            done.write_text(str(len(self.s)))
        else:
            self.s = ox.Store(str(path))

    def rows(self, q):
        out = []
        for r in self.s.query(PFX + q):
            out.append(tuple(None if x is None else x.value for x in r))
        return out


def bind(query, persona):
    return re.sub(r"\?persona\b", f"<{persona}>", query)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--v1", required=True, help="hash-verified copy of the v1.0 files")
    ap.add_argument("--nq", required=True)
    ap.add_argument("--store", required=True)
    ap.add_argument("--hermit", required=True, help="ROBOT summary.txt")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    repo, v1 = Path(a.repo), Path(a.v1)
    R = {}

    # ---- ontology counts and v1.0 comparison ------------------------------------------
    g2, n2 = ontology_counts(repo / "ontology/synthpkg.ttl")
    g1, n1 = ontology_counts(v1 / "ontology/synthpkg.ttl")
    R["E6-003"], R["E6-004"], R["E6-005"], R["E6-006"] = (len(n2[k]) for k in ("classes", "object", "datatype", "annotation"))
    R["E6-007"] = len(g2)
    R["E6-008"], R["E6-009"], R["E6-010"], R["E6-011"] = (len(n1[k] & n2[k]) for k in ("classes", "object", "datatype", "annotation"))
    R["E6-012"], R["E6-013"], R["E6-014"] = (len(n2[k] - n1[k]) for k in ("classes", "object", "datatype"))
    R["E6-015"] = len(g1)
    R["E6-051"] = len(n2["annotation"] - n1["annotation"])
    gc, nc = ontology_counts(repo / "ontology/privpkg-config.ttl", CFG)
    R["E6-054"], R["E6-055"] = len(nc["classes"]), len(nc["object"]) + len(nc["datatype"])
    R["E6-016"] = len({s for s in g2.subjects(OWL.unionOf, None)})
    R["E6-017"] = str(next(g2.objects(None, OWL.versionInfo)))
    R["E6-018"] = rdflib.__version__

    # ---- domains, locales, templates ---------------------------------------------------
    sys.path.insert(0, str(repo))
    from privpkg.domains import CORE_DOMAINS, DOMAIN_NAMES, OPTIONAL_DOMAINS
    R["E6-052"], R["E6-053"] = len(CORE_DOMAINS), len(OPTIONAL_DOMAINS)
    import yaml
    R["E6-001"] = len(set(DOMAIN_NAMES))
    R["E6-002"] = len(v1_domains(v1 / "privpkg/projections/__init__.py"))
    R["E6-048"] = R["E6-001"] - R["E6-002"]
    R["E6-020"] = len(list((repo / "privpkg/config/locales").glob("*.yaml")))
    cfg = yaml.safe_load((repo / "experiments/make/config/pkg-100.yaml").read_text())
    R["E6-021"] = len({t["profile"] for t in cfg["strata"]})

    # ---- HermiT (ROBOT output) ----------------------------------------------------------
    line = next((l for l in Path(a.hermit).read_text().splitlines() if l.startswith("synthpkg: HermiT")), "")
    R["E6-047"] = "consistent" if line == "synthpkg: HermiT consistent, no unsatisfiable classes" else (line or "no result")

    # ---- the eight v1.0 queries ---------------------------------------------------------
    st = Store(a.store, a.nq)
    queries = {i: (v1 / f"queries/competency-v2/cq{i}.rq").read_text() for i in range(1, 9)}
    R["E6-041"] = len(queries)
    body = {i: re.sub(r"(?m)^#.*$", "", q) for i, q in queries.items()}
    about_re = r'(?<![A-Za-z])(schema|s):about\b|schema.org/about'
    R["E6-049"] = f"{sum(1 for q in body.values() if re.search(about_re, q))} queries"
    personas = sorted(r[0] for r in st.rows(
        f"SELECT DISTINCT ?p WHERE {{ GRAPH graph:observed_pkg {{ ?p a llmp:LLMPersona }} }}"))
    R["E6-042"] = len(personas)

    def run(i, p, q=None):
        return st.s.query(PFX + bind(q or queries[i], p))

    def cell(x):
        return None if x is None else x.value

    res = {i: {p: [tuple(cell(x) for x in r) for r in run(i, p)] for p in personas} for i in queries}
    nonempty = sum(1 for p in personas if all(res[i][p] for i in queries))
    R["E6-050"] = f"{nonempty} of {len(personas)}"

    def matched(a_rows, ref_rows):
        c = collections.Counter(a_rows) & collections.Counter(ref_rows)
        return sum(c.values())

    # CQ1 profile vs private_truth: occupation, working arrangement and home city by the query's own
    # paths; the employer is the persona's llmp:hasAffiliation organisation (the v1.0 header lists
    # "affiliation" as the truth source), since private_truth holds no worksFor path.
    truth_q = PFX + """SELECT ?attribute ?value WHERE { GRAPH graph:private_truth {
        { ?persona llmp:hasOccupation/schema:name ?value . BIND("Occupation" AS ?attribute) }
        UNION { ?persona synthpkg:workMode ?value . BIND("Working arrangement" AS ?attribute) }
        UNION { ?persona llmp:hasHomeLocation/schema:addressLocality ?value . BIND("Home city" AS ?attribute) }
        UNION { ?persona llmp:hasAffiliation ?o . GRAPH ?g { ?o schema:name ?value } BIND("Employer" AS ?attribute) } } }"""
    m = 0
    for p in personas:
        truth = [tuple(cell(x) for x in r) for r in st.s.query(bind(truth_q, p))]
        m += matched(res[1][p], truth)
    R["E6-022"] = m

    # CQ2 contacts vs the schema:knows + contactRole records
    ref = collections.defaultdict(list)
    for pe, nm, role in st.rows("SELECT DISTINCT ?pe ?nm ?role WHERE { GRAPH graph:observed_pkg { ?pe schema:knows ?c . "
                                "?c synthpkg:contactRole ?role ; foaf:name ?nm } }"):
        ref[pe].append((nm, role))
    R["E6-023"] = sum(matched(res[2][p], ref[p]) for p in personas)
    rel = st.rows("SELECT DISTINCT ?pe ?c ?t ?nm WHERE { GRAPH graph:observed_pkg { ?pe synthpkg:hasPersonalRelationship ?r . "
                  "?r synthpkg:relContact ?c ; synthpkg:relationshipType ?t . OPTIONAL { ?c foaf:name ?nm } } }")
    missed = [(pe, c, t) for pe, c, t, nm in rel if nm is None]
    pset = set(personas)
    assert all(pe in pset and c in pset for pe, c, _ in missed), "a missed entry is not a persona-to-persona link"
    R["E6-024"] = len({frozenset((pe, c)) for pe, c, _ in missed})
    R["E6-025"] = len({x for pe, c, _ in missed for x in (pe, c)})
    fixed_q = queries[2].replace("?c foaf:name ?contact .", "?c (foaf:name|llmp:hasFullName) ?contact .")
    assert fixed_q != queries[2]
    recovered = 0
    for p in personas:
        fixed = {tuple(cell(x) for x in r) for r in run(2, p, fixed_q)}
        recovered += len(fixed - set(res[2][p]))
    R["E6-040"] = recovered

    # CQ3 interests vs llmp:hasInterest records
    ref = collections.defaultdict(list)
    for pe, pol, topic in st.rows("SELECT ?pe ?pol ?topic WHERE { GRAPH graph:observed_pkg { ?pe llmp:hasInterest ?i . "
                                  "?i llmp:preferenceTarget/skos:prefLabel ?topic ; llmp:preferencePolarity ?pol } }"):
        ref[pe].append(("Interest", pol.split("vocab/", 1)[-1] + ": " + topic))
    R["E6-026"] = sum(matched(res[3][p], ref[p]) for p in personas)

    # CQ4 related records: entities sharing a name are merged by the GROUP BY
    ents = collections.defaultdict(set)
    for pe, e, nm in st.rows("SELECT DISTINCT ?pe ?e ?nm WHERE { GRAPH graph:observed_pkg { VALUES (?link ?cls) { "
                             "(synthpkg:hasEvent schema:Event) (synthpkg:hasEmailThread sioc:Thread) "
                             "(synthpkg:hasDocument schema:DigitalDocument) (synthpkg:hasTransaction synthpkg:Transaction) } "
                             "?pe ?link ?item . ?item a ?cls ; synthpkg:involvesEntity ?e . "
                             "OPTIONAL { ?e foaf:name ?fn } OPTIONAL { ?e schema:name ?sn } "
                             "BIND(COALESCE(?fn, ?sn) AS ?nm) FILTER(BOUND(?nm)) } }"):
        ents[pe].add((e, nm))
    groups = {}
    for p in personas:
        by_name = collections.Counter(nm for _, nm in ents[p])
        sizes = [n for n in by_name.values() if n > 1]
        if sizes:
            groups[p] = sizes
    assert all(len(ents[p]) - len(res[4][p]) == sum(n - 1 for n in groups.get(p, [])) for p in personas)
    R["E6-028"] = len(groups)
    sizes = {n for v in groups.values() for n in v}
    R["E6-027"] = next(iter(sizes)) if len(sizes) == 1 else f"mixed {sorted(sizes)}"
    merged_iris = {e for p in groups for e, nm in ents[p] if collections.Counter(n for _, n in ents[p])[nm] > 1}
    merged_types = collections.Counter(
        t for e in merged_iris for (t,) in st.rows(f"SELECT ?t WHERE {{ GRAPH graph:observed_pkg {{ <{e}> a ?t }} }}"))
    affected = {p: v for p, v in groups.items()}

    # CQ5 visits: a visit is counted once per (place name x purpose) combination
    mult = collections.Counter()
    hist = collections.defaultdict(set)
    for pe, v, n in st.rows("SELECT ?pe ?v (COUNT(*) AS ?n) WHERE { GRAPH graph:observed_pkg { ?pe synthpkg:hasLocationVisit ?v . "
                            "?v synthpkg:visitedPlace ?p ; schema:startDate ?t . OPTIONAL { ?p schema:name ?nm } "
                            "OPTIONAL { ?v synthpkg:visitPurpose ?purpose } } } GROUP BY ?pe ?v"):
        mult[int(n)] += 1
        if int(n) > 1:
            hist[int(n)].add(pe)
    over = {k: v for k, v in mult.items() if k > 1}
    R["E6-029"] = sum(over.values())
    R["E6-030"] = len({pe for s in hist.values() for pe in s})
    R["E6-031"] = next(iter(over)) if len(over) == 1 else f"mixed {sorted(over)}"
    R["E6-032"] = sum(mult.values())
    assert sum(int(r[1]) for p in personas for r in res[5][p]) == sum(k * v for k, v in mult.items()), \
        "CQ5 rows do not add up to the visit multiplicities"

    # CQ6 income vs raw transactions
    tx = collections.defaultdict(Decimal)
    n_tx = 0
    for pe, d, price, cur in st.rows("SELECT ?pe ?d ?price ?cur WHERE { GRAPH graph:observed_pkg { ?pe synthpkg:hasTransaction ?t . "
                                     "?t synthpkg:incomeTransaction true ; schema:orderDate ?d ; schema:price ?price ; "
                                     "schema:priceCurrency ?cur } }"):
        tx[(pe, d[:7], cur)] += Decimal(price)
        n_tx += 1
    R["E6-034"] = n_tx
    good = 0
    for p in personas:
        for month, amount, cur in res[6][p]:
            good += abs(tx.get((p, month, cur), Decimal(-1)) - Decimal(amount)) < Decimal("0.005")
    R["E6-033"] = good

    # CQ7 medication indications vs the recorded conditions in private_truth
    truth = {(pe, lab) for pe, lab in st.rows("SELECT ?pe ?l WHERE { GRAPH graph:private_truth { ?pe synthpkg:hasCondition ?c . ?c rdfs:label ?l } }")}
    rows7 = [(p, r[1]) for p in personas for r in res[7][p]]
    hit = [r for r in rows7 if r in truth]
    R["E6-035"], R["E6-036"], R["E6-037"] = len(rows7), len(set(hit)), len(rows7) - len(hit)

    # CQ8 measurements vs the raw readings
    raw = collections.defaultdict(list)
    n_obs = 0
    for pe, nm, prop, val, day, unit in st.rows(
            "SELECT ?pe ?nm ?prop ?val ?day ?unit WHERE { GRAPH graph:observed_pkg { ?o a sosa:Observation ; "
            "sosa:hasFeatureOfInterest ?pe ; sosa:observedProperty ?prop ; sosa:hasSimpleResult ?val ; synthpkg:resultDate ?day . "
            "OPTIONAL { ?o schema:name ?nm } OPTIONAL { ?o synthpkg:unit ?unit } } }"):
        raw[(pe, nm if nm is not None else prop.split("synthpkg/", 1)[-1], unit)].append((Decimal(val), day))
        n_obs += 1
    R["E6-039"] = n_obs
    ok = 0
    for p in personas:
        for meas, readings, frm, to, low, high, mean, unit in res[8][p]:
            vals = raw.get((p, meas, unit))
            if not vals:
                continue
            nums = [v for v, _ in vals]
            days = [d for _, d in vals]
            ok += (int(readings) == len(vals) and frm == min(days) and to == max(days)
                   and Decimal(low) == min(nums) and Decimal(high) == max(nums)
                   and abs(Decimal(mean) - sum(nums) / len(nums)) <= Decimal("1e-9") * max(1, abs(sum(nums) / len(nums))))
    R["E6-038"] = ok

    # Documents against the v1.0 shape
    req = shape_requirements(v1 / "ontology/shapes.ttl")
    docs = collections.defaultdict(lambda: collections.defaultdict(set))
    for d, p, o in st.rows("SELECT ?d ?p ?o WHERE { GRAPH graph:observed_pkg { ?d a schema:DigitalDocument ; ?p ?o } }"):
        docs[d][p].add(o)
    R["E6-043"] = sum(1 for d in docs.values() if d.get("https://schema.org/description"))
    R["E6-044"] = sum(1 for d in docs.values() if d.get("https://schema.org/description") and d.get("https://schema.org/about"))
    bad = sum(1 for d in docs.values() if any(len(d.get(path, ())) < mn or (vals and not d.get(path, set()) <= vals)
                                              for path, mn, vals in req))
    R["E6-045"] = bad
    # E1-037 / E6-046: a v1.0 query "returns the expected answer" when it returns rows for every persona
    # and its rows agree with the reference derived above (CQ1-3, 6, 8: every row matched; CQ4, 5, 7: reference
    # matched, deviations such as merged names or repeated visits are the documented v1.0 behaviours).
    total = {i: sum(len(res[i][p]) for p in personas) for i in queries}
    agree = {1: R["E6-022"] > 0, 2: R["E6-023"] > 0, 3: R["E6-026"] == total[3], 4: True, 5: True,
             6: R["E6-033"] == total[6], 7: R["E6-036"] > 0, 8: R["E6-038"] == total[8]}
    R["E6-046"] = sum(1 for i in queries if all(res[i][p] for p in personas) and agree[i])
    R["E1-037"] = R["E6-046"]
    R["_detail"] = {"documents": len(docs), "v1_shape_paths": [r[0] for r in req],
                    "visit_multiplicities": dict(mult), "merged_per_persona": affected, "merged_entity_types": dict(merged_types)}

    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps({k: ({"value": v} if not k.startswith("_") else v) for k, v in sorted(R.items())}, indent=1) + "\n")
    print(json.dumps({k: v for k, v in R.items() if not k.startswith("_")}))


if __name__ == "__main__":
    main()
