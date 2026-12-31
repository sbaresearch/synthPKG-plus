"""Check how the life domains are registered: ``synthpkg domains check``.

A domain is registered in several places that nothing ties together: the registry in
``domains.py``, its projection module, the ontology and its shapes, the longitudinal
history lists, hard-coded domain counts in checks and tests, and the domain docs. This
check reads them all and reports what is missing or inconsistent, so adding or removing
a domain no longer depends on remembering every place.

Static checks read source and ontology files only. With ``--run`` it also generates
offline personas and checks the rules a domain must follow towards the shared core:
output independent of projection order, no minted IRIs that belong to the shared place
registry, no dangling links into the persona's data, and no contradiction of what the
core says about the owner.

Warnings mark patterns that caused bugs before (a rebuilt life plan, the home taken from
the persona, the global random module, undeclared backbone reads); they are reported but
do not fail the check.
"""
from __future__ import annotations

import ast
import dataclasses
import random
import re
from pathlib import Path

PKG = Path(__file__).resolve().parent          # synthpkg/privpkg
ROOT = PKG.parent                              # synthpkg
ONTOLOGY = ROOT / "ontology"
SYNTHPKG = "https://w3id.org/synthpkg/"

OK, WARN, FAIL = "ok", "warn", "FAIL"
CQ_DIR = ROOT / "queries" / "domains"
CQ_PREFIXES = """PREFIX synthpkg: <https://w3id.org/synthpkg/>
PREFIX schema: <https://schema.org/>
PREFIX llmp: <https://w3id.org/llm-persona#>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
"""


@dataclasses.dataclass
class Finding:
    domain: str          # a domain name, or "*" for checks across domains
    check: str
    status: str
    detail: str = ""


# ── sources ───────────────────────────────────────────────────────────────────

def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def domain_sources(name: str) -> dict[str, str]:
    """The projection module and, if there is one, the generator module of the same name."""
    out = {}
    for p in (PKG / "projections" / f"{name}.py", PKG / "generator" / f"{name}.py"):
        if p.exists():
            out[str(p.relative_to(ROOT))] = _read(p)
    return out


def _tuple_names(src: str, var: str) -> set[str] | None:
    """String items of a module-level tuple assignment such as ``SHARED = (...)``."""
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == var for t in node.targets):
            if isinstance(node.value, (ast.Tuple, ast.List)):
                return {e.value for e in node.value.elts if isinstance(e, ast.Constant)}
    return None


def ontology_terms() -> set[str]:
    """Local names of every synthpkg: term declared in the ontology files (not the shapes)."""
    from rdflib import Graph, RDF, URIRef
    g = Graph()
    for f in ("synthpkg.ttl", "privpkg-config.ttl", "background_kg.ttl", "calibration.ttl"):
        if (ONTOLOGY / f).exists():
            g.parse(ONTOLOGY / f)
    return {str(s)[len(SYNTHPKG):] for s in g.subjects(RDF.type, None)
            if isinstance(s, URIRef) and str(s).startswith(SYNTHPKG) and "/" not in str(s)[len(SYNTHPKG):]}


def used_terms(src: str) -> set[str]:
    """synthpkg terms a module uses, through whatever alias it gives PRIVPKG."""
    aliases = {"PRIVPKG"} | set(re.findall(r"PRIVPKG as (\w+)", src))
    terms = set()
    for a in aliases:
        terms |= set(re.findall(rf"\b{a}\.([A-Za-z_]\w*)", src))
        terms |= set(re.findall(rf"\b{a}\[\s*[\"']([A-Za-z_]\w*)[\"']\s*\]", src))
    # Namespace methods and Python attributes are not ontology terms.
    return {t for t in terms if not t.startswith("_") and t not in {"term", "uri", "title"}}


# ── static checks ─────────────────────────────────────────────────────────────

def check_registry(domains) -> list[Finding]:
    from privpkg.domains import ADDITIONAL_DOMAINS
    out = []
    kinds = list(ADDITIONAL_DOMAINS.values())
    dup = {k for k in kinds if kinds.count(k) > 1}
    out.append(Finding("*", "period kinds unique", FAIL if dup else OK,
                       f"repeated: {sorted(dup)}" if dup else ""))
    modules = {p.stem for p in (PKG / "projections").glob("*.py")
               if re.search(r"^def project\(\s*state\b", _read(p), re.M)}
    orphans = sorted(modules - set(domains) - {"core"})
    out.append(Finding("*", "every projection module is registered", FAIL if orphans else OK,
                       f"not in domains.py: {orphans}" if orphans else ""))
    return out


def check_counts(n: int) -> list[Finding]:
    """Hard-coded domain counts that must equal the registry size."""
    words = COUNT_WORDS
    rules = COUNT_RULES + ADDITIONAL_COUNT_RULES
    n_additional = _additional_count()
    out = []
    for rel, pat in rules:
        src = _read(ROOT / rel)
        found = re.findall(pat, src)
        want = n_additional if (rel, pat) in ADDITIONAL_COUNT_RULES else n
        if not found:
            out.append(Finding("*", f"count in {rel}", WARN, f"pattern not found: {pat}"))
            continue
        vals = [int(v) if v.isdigit() else next((k for k, w in words.items() if w == v), -1)
                for v in found]
        bad = [v for v in vals if v != want]
        out.append(Finding("*", f"count in {rel}", FAIL if bad else OK,
                           f"says {bad[0]}, registry has {want}" if bad else ""))
    return out


COUNT_WORDS = {10: "ten", 11: "eleven", 12: "twelve", 13: "thirteen", 14: "fourteen",
               15: "fifteen", 16: "sixteen", 17: "seventeen", 18: "eighteen", 19: "nineteen",
               20: "twenty", 21: "twentyone", 22: "twentytwo", 23: "twentythree",
               24: "twentyfour", 25: "twentyfive"}
#: Hard-coded counts of all registered domains; the domain wizard rewrites them.
COUNT_RULES = [
    ("privpkg/domain_check.py", r"len\(DOMAIN_NAMES\) == (\d+)"),
    ("privpkg/domain_check.py", r"Expected (\d+) declared domains"),
    ("privpkg/projections/__init__.py", r"(?:profile|SynthPKG\+) has (\d+) life domains"),
    ("ontology/DOMAINS.md", r"registers (\d+) domain modules"),
    ("ontology/DOMAINS.md", r"All (\d+) domains were active"),
    ("tests/test_make_domains.py", r"len\(set\(DOMAIN_NAMES\)\) == (\d+)"),
    ("tests/test_projection_isolation.py", r"covers_(\w+)_domains_plus_core"),
]
#: Hard-coded counts of the additional (non-v1.0) domains.
ADDITIONAL_COUNT_RULES = [
    ("tests/test_make_domains.py", r"len\(ADDITIONAL_DOMAINS\) == (\d+)"),
]


def _additional_count() -> int:
    src = _read(PKG / "domains.py")
    block = re.search(r"ADDITIONAL_DOMAINS = MappingProxyType\(\{(.*?)\}\)", src, re.S)
    return len(re.findall(r'"(\w+)"\s*:', block.group(1))) if block else -1


def check_domain(name: str, terms: set[str], ctx: dict) -> list[Finding]:
    from privpkg.domains import ADDITIONAL_DOMAINS
    out = []
    srcs = domain_sources(name)
    proj = _read(PKG / "projections" / f"{name}.py")
    has = re.search(r"^def project\(\s*state\b", proj, re.M) is not None
    out.append(Finding(name, "projection module", OK if has else FAIL,
                       "" if has else (f"privpkg/projections/{name}.py has no project(state, kb)"
                                       if proj else f"missing privpkg/projections/{name}.py")))

    used = set().union(*(used_terms(s) for s in srcs.values())) if srcs else set()
    missing = sorted(used - terms)
    out.append(Finding(name, "ontology terms declared", FAIL if missing else OK,
                       f"not in the ontology: {', '.join(missing)}" if missing else ""))

    if name in ADDITIONAL_DOMAINS:
        kind = ADDITIONAL_DOMAINS[name]
        cls = ctx["kind_shapes"].get(kind)
        out.append(Finding(name, "period kind has a timeline shape",
                           OK if cls and cls in used else FAIL,
                           "" if cls and cls in used else
                           (f'no shape for kind "{kind}" in shapes-timeline.ttl' if not cls else
                            f'the shape for kind "{kind}" expects synthpkg:{cls}, which the domain never uses')))

    where = [k for k in ("DYNAMIC", "SHARED", "special") if name in ctx["longitudinal"][k]]
    out.append(Finding(name, "longitudinal histories", OK if len(where) == 1 else FAIL,
                       "" if len(where) == 1 else
                       ("in none of DYNAMIC, SHARED or the per-phase domains of longitudinal.py"
                        if not where else f"in more than one group: {where}")))

    if name in ADDITIONAL_DOMAINS:
        in_docs = re.search(rf"\|\s*`{re.escape(name)}`\s*\|", ctx["docs"]) is not None
        out.append(Finding(name, "documented in DOMAINS.md", OK if in_docs else FAIL,
                           "" if in_docs else "no table row with the module name"))

    out += check_cq_file(name, terms, ctx)

    # Patterns that caused bugs before.
    read = set()
    for s in srcs.values():
        read |= set(re.findall(r"\bbackbone\.(\w+)", s)) | set(re.findall(r"\bbb\.(\w+)", s))
    read &= ctx["backbone_fields"]
    declared = ctx["reads"].get(name)
    if declared is None:
        out.append(Finding(name, "backbone reads declared", FAIL,
                           f"privpkg/projections/{name}.py has no READS tuple"))
    else:
        unknown = sorted(set(declared) - ctx["backbone_fields"])
        undeclared = sorted(read - set(declared))
        from privpkg.domains import OPTIONAL_DOMAINS
        reads_others = (name not in OPTIONAL_DOMAINS and "contributed_places" in declared)
        out.append(Finding(name, "core domain reads no contribution",
                           FAIL if reads_others else OK,
                           "a core domain must give the same output with every optional domain off; "
                           "it may not read contributed_places" if reads_others else ""))
        out.append(Finding(name, "backbone reads declared",
                           FAIL if unknown else WARN if undeclared else OK,
                           f"READS names fields the backbone lacks: {', '.join(unknown)}" if unknown else
                           f"the source reads but READS omits: {', '.join(undeclared)}" if undeclared else ""))
    for rel, s in srcs.items():
        # A rebuild is allowed only as the fallback for callers without a state.
        if re.search(r"(?<!plan if plan is not None else )\bbuild_life_plan\(", s):
            out.append(Finding(name, "uses the shared life plan", WARN,
                               f"{rel} rebuilds the life plan instead of reading the state"))
        if re.search(r"\bpersona\.home_(city|lat|lon)\b|\bp\.home_(city|lat|lon)\b", s):
            out.append(Finding(name, "home from the life plan", WARN,
                               f"{rel} reads the home from the persona (wrong after a move)"))
        fns = {f for f in dir(random) if not f.startswith("_") and f[0].islower()} - {"Random", "SystemRandom"}
        calls = sorted(set(re.findall(r"\brandom\.(\w+)\(", s)) & fns)
        if calls:
            out.append(Finding(name, "own random stream", WARN,
                               f"{rel} uses the global random module: {', '.join(calls)}"))
    return out


# ── domain competency questions ──────────────────────────────────────────────

def load_cqs(name: str):
    """The domain's competency questions (queries/domains/<name>.yaml), or None."""
    path = CQ_DIR / f"{name}.yaml"
    if not path.exists():
        return None
    import yaml
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _expect_path(expect: dict):
    return expect.get("rows") or expect.get("count")


def check_cq_file(name: str, terms: set[str], ctx: dict) -> list[Finding]:
    rel = f"queries/domains/{name}.yaml"
    try:
        data = load_cqs(name)
    except Exception as exc:
        return [Finding(name, "domain competency questions", FAIL, f"{rel}: {exc}")]
    if data is None:
        return [Finding(name, "domain competency questions", WARN, f"none yet: no {rel}")]
    qs = data.get("questions") or []
    if not qs:
        return [Finding(name, "domain competency questions", FAIL, f"{rel} lists no questions")]
    out = [Finding(name, "domain competency questions", OK, f"{len(qs)} in {rel}")]
    planned = data.get("planned") or []
    if planned:
        out.append(Finding(name, "planned questions", WARN,
                           f"{len(planned)} in {rel} still need a query and an expected answer"))
    if data.get("graph", "observed") not in ("observed", "private"):
        out.append(Finding(name, "domain competency questions", FAIL,
                           f"{rel}: graph must be observed or private"))
    from rdflib.plugins.sparql import prepareQuery
    for q in qs:
        qid = q.get("id", "?")
        problems = []
        if not q.get("question") or not q.get("query"):
            problems.append("needs both a question and a query")
        else:
            try:
                prepareQuery(CQ_PREFIXES + q["query"])
            except Exception as exc:
                problems.append(f"query does not parse: {exc}")
            unknown = sorted(set(re.findall(r"synthpkg:([A-Za-z_]\w*)", q["query"])) - terms)
            if unknown:
                problems.append(f"terms not in the ontology: {', '.join(unknown)}")
        expect = q.get("expect") or {}
        path = _expect_path(expect)
        if not path:
            problems.append("expect needs rows or count")
        elif path.split(".")[0] not in ctx["backbone_fields"]:
            problems.append(f"expect names {path}, but the backbone has no field {path.split('.')[0]}")
        if "rows" in expect and not expect.get("columns"):
            problems.append("rows needs columns (query variable: item attribute)")
        out.append(Finding(name, f"CQ {qid} well formed", FAIL if problems else OK, "; ".join(problems)))
    return out


def _resolve(backbone, path: str):
    """Follow a dotted path; a step into ((key, value), ...) pairs, such as
    contributed_places.<domain>, picks the value of that key (empty if absent)."""
    value = backbone
    for part in path.split("."):
        if isinstance(value, tuple) and all(isinstance(v, tuple) and len(v) == 2 for v in value):
            value = dict(value).get(part, ())
        else:
            value = getattr(value, part)
    return list(value or ())


def _as_text(v) -> str:
    return v.isoformat() if hasattr(v, "isoformat") else str(v)


def run_cqs(name: str, state, graph, owner) -> list[tuple[str, str, str, int]]:
    """(id, status, detail, expected items) for each of the domain's questions on one persona."""
    import datetime
    from rdflib.plugins.sparql import prepareQuery
    data = load_cqs(name) or {}
    results = []
    for q in data.get("questions") or []:
        expect = q.get("expect") or {}
        try:
            items = _resolve(state.backbone, _expect_path(expect))
            if expect.get("on"):
                day = datetime.date.fromisoformat(str(expect["on"]))
                items = [i for i in items if i.start_date <= day
                         and (getattr(i, "end_date", None) is None or i.end_date >= day)]
            rows = list(graph.query(prepareQuery(CQ_PREFIXES + q["query"]),
                                    initBindings={"owner": owner}))
        except Exception as exc:
            results.append((q.get("id", "?"), FAIL, f"{type(exc).__name__}: {exc}", 0))
            continue
        if "count" in expect:
            got = int(rows[0][0]) if rows else 0
            ok = got == len(items)
            detail = "" if ok else f"answer {got}, the plan has {len(items)}"
        else:
            cols = list(expect["columns"].items())
            want = {tuple(_as_text(getattr(i, attr)) for _, attr in cols) for i in items}
            got = {tuple(_as_text(r[var].toPython() if r[var] is not None else None)
                         for var, _ in cols) for r in rows}
            ok = got == want
            detail = "" if ok else (f"missing {sorted(want - got)[:3]}" if want - got else "") + \
                (f" unexpected {sorted(got - want)[:3]}" if got - want else "")
        results.append((q.get("id", "?"), OK if ok else FAIL, detail.strip(), len(items)))
    return results


def static_context() -> dict:
    # Read the Backbone fields from source: importing privpkg.projections would fail
    # outright if a registered projection module is broken, which this check must report.
    state_src = _read(PKG / "projections" / "state.py")
    backbone = next(n for n in ast.parse(state_src).body
                    if isinstance(n, ast.ClassDef) and n.name == "Backbone")
    fields = {n.target.id for n in backbone.body
              if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)}
    lon = _read(PKG / "generator" / "longitudinal.py")
    special = set()
    for group in re.findall(r'for name in \(([^)]*)\):', lon):
        special |= set(re.findall(r'"(\w+)"', group))
    special |= set(re.findall(r'g, p, "(\w+)", P\.\w+Period', lon))
    return {
        "kind_shapes": {k: c for c, k in re.findall(
            r'sh:class synthpkg:(\w+) ; sh:property \[ sh:path synthpkg:kind ; sh:hasValue "(\w+)"',
            _read(ONTOLOGY / "shapes-timeline.ttl"))},
        "docs": _read(ONTOLOGY / "DOMAINS.md"),
        "backbone_fields": fields,
        "longitudinal": {"DYNAMIC": _tuple_names(lon, "DYNAMIC") or set(),
                         "SHARED": _tuple_names(lon, "SHARED") or set(),
                         "special": special},
    }


# ── checks on generated output ────────────────────────────────────────────────

def check_output(archetypes, seed=42) -> list[Finding]:
    import os
    from unittest.mock import patch
    from rdflib import ConjunctiveGraph, Graph, RDF, URIRef
    from privpkg.config.generation_config import DEFAULT_GEN_CONFIG
    from privpkg.config.locale_config import get_locale
    from privpkg.generator.main import _build_narrative
    from privpkg.generator.personas import PersonaFactory
    from privpkg.namespaces import DATA, NAMED_GRAPHS, persona_scope
    from privpkg.projections import PROJECTIONS, BackgroundKnowledge, build_generator_state, run_projections

    out = []
    cq_runs = {}   # (domain, id) -> list of (archetype, status, detail, expected)
    for archetype in archetypes:
        with patch.dict(os.environ, {"SYNTHPKG_ALLOW_NO_OSM": "1"}), patch(
                "privpkg.generator.personas._osm_grounded_locations", return_value=(None, None, {})):
            # Each domain's fixed coverage option (CONFIG_KEY/COVERAGE in its module), so
            # the domain questions are exercised whatever the random draw would give.
            import dataclasses
            from privpkg.domain_check import coverage_options
            config = dataclasses.replace(DEFAULT_GEN_CONFIG, timeline=dict(
                DEFAULT_GEN_CONFIG.timeline, **coverage_options(archetype)))
            persona = PersonaFactory(seed=seed, locale_config=get_locale("AT"),
                                     generation_config=config).generate(archetype)
            with persona_scope(persona):
                state = build_generator_state(persona, _build_narrative(persona, None, None),
                                              sensor_days=2)
                kb = BackgroundKnowledge(persona.locale_config, persona.generation_config)
                per = {name: PROJECTIONS[name](state, kb) for name in PROJECTIONS}
                first, reverse = ConjunctiveGraph(), ConjunctiveGraph()
                run_projections(state, kb, first)
                run_projections(state, kb, reverse, order=list(reversed(PROJECTIONS)))
                prefix = str(DATA[persona.id])   # the data namespace depends on the scope
        tag = f"[{archetype}]"
        observed = first.get_context(NAMED_GRAPHS["observed_pkg"])
        private = first.get_context(NAMED_GRAPHS["private_truth"])
        for name in per:
            if (CQ_DIR / f"{name}.yaml").exists():
                graph = private if (load_cqs(name) or {}).get("graph") == "private" else observed
                for qid, status, detail, n in run_cqs(name, state, graph, URIRef(prefix)):
                    cq_runs.setdefault((name, qid), []).append((archetype, status, detail, n))
        same = all(set(first.get_context(NAMED_GRAPHS[k])) == set(reverse.get_context(NAMED_GRAPHS[k]))
                   for k in ("observed_pkg", "private_truth", "benchmark_annotations"))
        out.append(Finding("*", f"output independent of projection order {tag}",
                           OK if same else FAIL, "" if same else "a projection uses shared mutable state"))

        owner = URIRef(prefix)
        registry = {str(p.iri) for p in state.backbone.places}
        registry |= {str(p.iri) for _, refs in state.backbone.contributed_places for p in refs}
        typed = {s for g in first.contexts() for s in g.subjects(RDF.type, None)}
        shared_place = re.compile(re.escape(prefix) + r"_(location|place)_")
        core_owner = {}
        for g in per["core"]:
            for p_, o in g.predicate_objects(owner):
                core_owner.setdefault(p_, set()).add(o)
        single = {p_: v for p_, v in core_owner.items() if len(v) == 1 and p_ != RDF.type}
        # Places outside the registry: a domain's own place is allowed; the same place
        # described by two domains is sharing the registry does not know about.
        described = {name: {str(s_) for g in res for s_ in g.subjects()
                            if shared_place.match(str(s_)) and str(s_) not in registry}
                     for name, res in per.items()}
        for name, res in per.items():
            own = described[name]
            shared = sorted(n for n in own if any(n in v for k, v in described.items() if k != name))
            if shared:
                others = sorted({k for k, v in described.items() if k != name and shared[0] in v})
                out.append(Finding(name, f"places outside the registry not shared {tag}", FAIL,
                                   f"{len(shared)} also described by {', '.join(others)}, "
                                   f"e.g. {shared[0][len(prefix):]}"))
            else:
                out.append(Finding(name, f"places outside the registry not shared {tag}",
                                   WARN if own else OK,
                                   f"{len(own)} own place(s) in the shared place namespace, "
                                   f"e.g. {sorted(own)[0][len(prefix):]}" if own else ""))
            objs = {o for g in res for o in g.objects() if isinstance(o, URIRef)
                    and str(o).startswith(prefix + "_")}
            dangling = sorted(objs - typed)
            out.append(Finding(name, f"links point at existing nodes {tag}",
                               WARN if dangling else OK,
                               f"{len(dangling)} untyped, e.g. {dangling[0][len(prefix):]}" if dangling else ""))
            if name == "core":
                continue
            clash = []
            for g in res:
                for p_, o in g.predicate_objects(owner):
                    if p_ in single and o not in single[p_]:
                        clash.append(str(p_).rsplit("/", 1)[-1].rsplit("#", 1)[-1])
            out.append(Finding(name, f"agrees with the core about the owner {tag}",
                               FAIL if clash else OK,
                               f"different value for: {', '.join(sorted(set(clash)))}" if clash else ""))
    for (name, qid), runs in sorted(cq_runs.items()):
        bad = [r for r in runs if r[1] != OK]
        used = [r for r in runs if r[3] > 0]
        if bad:
            a, _, detail, _ = bad[0]
            out.append(Finding(name, f"CQ {qid} answered correctly", FAIL, f"[{a}] {detail}"))
        elif not used:
            out.append(Finding(name, f"CQ {qid} answered correctly", WARN,
                               f"never exercised: the plan is empty for {', '.join(r[0] for r in runs)}"))
        else:
            out.append(Finding(name, f"CQ {qid} answered correctly", OK,
                               f"matches the plan for {len(runs)} persona(s), {len(used)} with data"))
    return out


# ── command ───────────────────────────────────────────────────────────────────

def check(domains=None, run_archetypes=()) -> list[Finding]:
    from privpkg.domains import DOMAIN_NAMES
    names = list(domains or DOMAIN_NAMES)
    unknown = sorted(set(names) - set(DOMAIN_NAMES))
    findings = [Finding(d, "registered in domains.py", FAIL, "unknown domain") for d in unknown]
    findings += check_registry(DOMAIN_NAMES) + check_counts(len(DOMAIN_NAMES))
    terms, ctx = ontology_terms(), static_context()
    from privpkg.domains import declared_reads
    ctx["reads"] = declared_reads()
    try:
        from privpkg.generator.instantiation import BACKBONE_CONSUMERS
        ctx["consumers"] = BACKBONE_CONSUMERS
    except Exception as exc:  # a broken registered module breaks every import of the package
        ctx["consumers"] = {}
        findings.append(Finding("*", "projection modules import", FAIL, f"{type(exc).__name__}: {exc}"))
        run_archetypes = ()
    for name in names:
        if name not in unknown:
            findings += check_domain(name, terms, ctx)
    if run_archetypes:
        keep = set(names) | {"*", "core"}
        findings += [f for f in check_output(run_archetypes) if f.domain in keep]
    return findings


def add_arguments(p) -> None:
    sub = p.add_subparsers(dest="domains_command", metavar="ACTION", required=True)
    c = sub.add_parser("check", help="report how each domain is registered")
    c.add_argument("names", nargs="*", help="domains to check (default: all)")
    c.add_argument("--run", nargs="*", metavar="ARCHETYPE", default=None,
                   help="also generate offline personas and check the output "
                        "(default archetypes: student parent_caregiver retiree)")
    c.add_argument("--all", action="store_true", help="also list checks that passed")
    from privpkg.domain_wizard import add_parsers
    add_parsers(sub)


def run(args) -> int:
    if args.domains_command in ("new", "remove"):
        from privpkg import domain_wizard
        return (domain_wizard.main_new if args.domains_command == "new"
                else domain_wizard.main_remove)(args)
    archetypes = ()
    if args.run is not None:
        archetypes = tuple(args.run) or ("student", "parent_caregiver", "retiree")
    findings = check(args.names, archetypes)
    fails = [f for f in findings if f.status == FAIL]
    warns = [f for f in findings if f.status == WARN]
    shown = findings if args.all else fails + warns
    width = max((len(f.domain) for f in shown), default=1)
    for f in sorted(shown, key=lambda f: ({FAIL: 0, WARN: 1, OK: 2}[f.status], f.domain, f.check)):
        print(f"{f.status:4}  {f.domain:<{width}}  {f.check}" + (f": {f.detail}" if f.detail else ""))
    print(f"{len(findings)} checks: {len(fails)} failed, {len(warns)} warnings")
    return 1 if fails else 0
