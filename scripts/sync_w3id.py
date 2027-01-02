#!/usr/bin/env python3
"""Copy the ontologies to the directory that w3id.org will serve.

`https://w3id.org/synthpkg/` is the IRI of every term in every generated triple;
the ontology document that defines them is `https://w3id.org/synthpkg-plus/`
(published here as `synthpkg-plus.ttl`), so the file served there is the
definition a third party actually reads. It is a copy,
and a copy drifts: before 2026-09-20 `docs/w3id/synthpkg.ttl` (now `synthpkg-plus.ttl`) was an older
ontology than `ontology/synthpkg.ttl`, which would have served a consumer
a vocabulary the data does not use.

Run this after changing an ontology; `tests/test_w3id_publication.py` fails
when the copies differ.

Usage:
    .venv/bin/python scripts/sync_w3id.py [--check] [--docs] [--widoco [--widoco-jar PATH]]
"""
from __future__ import annotations

import argparse
from html import escape as esc
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

DEFAULT_WIDOCO_JAR = REPO / "tools" / "widoco-1.4.26-jar-with-dependencies_JDK-17.jar"

#: source -> path under docs/w3id/ that w3id.org resolves to.
PUBLISHED = {
    "ontology/synthpkg.ttl": "synthpkg-plus.ttl",
    "ontology/privpkg-config.ttl": "privpkg-config.ttl",
    "ontology/calibration.ttl": "calibration.ttl",
    "ontology/shapes.ttl": "shapes.ttl",
    "ontology/shapes-config.ttl": "shapes-config.ttl",
    "ontology/shapes-llmp-card.ttl": "shapes-llmp-card.ttl",
}


#: Human-readable documentation generated from a module by pyLODE.
GENERATED_DOCS = {
    "ontology/synthpkg.ttl": "index.html",
    "ontology/privpkg-config.ttl": "config.html",
}


def _pylode_source(src: Path, tmp: Path) -> Path:
    """Copy of `src` in which the archetype scheme is not typed skos:ConceptScheme.

    pyLODE (profile ontpub) merges the titles of every owl:Ontology and every
    skos:ConceptScheme in the file, so the scheme's rdfs:label was appended to the
    ontology title (`<h1>...OntologyPersona Archetype Scheme</h1>`). Only this
    temporary copy is altered; the published ontology keeps the ConceptScheme.
    """
    from rdflib import Graph, RDF
    from rdflib.namespace import SKOS
    g = Graph().parse(src)
    g.remove((None, RDF.type, SKOS.ConceptScheme))
    out = tmp / src.name
    g.serialize(out, format="turtle")
    return out


#: Reuse note shown in the WIDOCO description (not stored as a triple in synthpkg.ttl).
EXTERNAL_PROPERTIES_NOTE = (
    "External properties (FOAF, schema.org, SKOS, PROV, LLMP) are reused as published, "
    "without adding domain or range axioms, to avoid ontology hijacking. Their usage within "
    "SynthPKG is constrained by SHACL shapes (<code>shapes.ttl</code>). Visualisations such as "
    "WebVOWL therefore show them attached to owl:Thing.")


def _add_external_note(html_path: Path) -> None:
    """Append EXTERNAL_PROPERTIES_NOTE to the WIDOCO description section."""
    html = html_path.read_text(encoding="utf-8")
    m = re.search(r'(<div id="description".*?</span>)(</div>)', html, flags=re.S)
    if m is None:
        raise SystemExit("WIDOCO description section not found")
    html = (html[:m.end(1)] + f"\n<p>{EXTERNAL_PROPERTIES_NOTE}</p>" + html[m.start(2):])
    html_path.write_text(html, encoding="utf-8")


#: WIDOCO derives "Latest version" from vann:preferredNamespaceUri, which must stay the
#: data namespace (https://w3id.org/synthpkg/); the ontology document itself lives here.
LATEST_VERSION = "https://w3id.org/synthpkg-plus/"


def _fix_widoco_header(html_path: Path) -> None:
    """Point "Latest version" at the ontology IRI and drop the dead OOPS! entry."""
    html = html_path.read_text(encoding="utf-8")
    html, n = re.subn(
        r'(<dt>Latest version:</dt>\s*<dd>)<a href="[^"]*">[^<]*</a>(</dd>)',
        rf'\1<a href="{LATEST_VERSION}">{LATEST_VERSION}</a>\2', html, count=1)
    if n != 1:
        raise SystemExit("WIDOCO 'Latest version' entry not found")
    # OOPS! evaluation is not generated (no -oops), so OOPSevaluation/oopsEval.html would 404.
    html = re.sub(r"<!--\s*<dt>Evaluation:</dt>.*?-->", "", html, count=1, flags=re.S)
    if "OOPSevaluation" in html:
        raise SystemExit("WIDOCO page still links to OOPSevaluation")
    html_path.write_text(html, encoding="utf-8")


SYNTHPKG_NS = "https://w3id.org/synthpkg/"
_ENTITY = re.compile(r'class="[^"]*entity" id="([^"]+)">.*?<th>IRI</th>\s*<td>\s*<code>([^<]+)</code>', re.S)


def _stable_anchors(html_path: Path) -> list[str]:
    """Make every synthpkg term's pyLODE id equal its local name.

    The live rule `^<Term>$ -> index.html#<Term>` (ids/synthpkg-plus/.htaccess) needs id="<Term>".
    pyLODE derives ids from labels (synthpkg:kind -> `scenariocategory`, lifeDomain -> `lifedomain`)
    and numbers duplicates (synthpkg:Activity -> `Activity1`; prov:Activity owns `Activity`).
    A homonym that holds the wanted id is renamed `<namespace>_<name>` (prov_Activity); ids and
    `href="#..."` links are remapped in one pass.
    """
    html = html_path.read_text(encoding="utf-8")
    ents = [(m.group(1), m.group(2)) for m in _ENTITY.finditer(html)]
    iri_of = dict(ents)
    remap = {}
    for eid, iri in ents:
        if iri.startswith(SYNTHPKG_NS) and "/" not in iri[len(SYNTHPKG_NS):]:
            want = iri[len(SYNTHPKG_NS):]
            if eid != want:
                remap[eid] = want
    for eid, want in list(remap.items()):
        other = iri_of.get(want)
        if other is not None and want not in remap:  # homonym from another vocabulary
            prefix = other[:len(other) - len(want)].rstrip("#/").rsplit("/", 1)[-1]
            remap[want] = f"{prefix}_{want}"
    if len(set(remap.values())) != len(remap):
        raise SystemExit("anchor remap is not injective")
    html = re.sub(r'(\bid="|href="#)([^"]+)"',
                  lambda m: f'{m.group(1)}{remap.get(m.group(2), m.group(2))}"', html)
    html_path.write_text(html, encoding="utf-8")
    return [f"{a} -> {b}" for a, b in sorted(remap.items())]


#: The FHIR classes are minted in the unversioned namespace http://hl7.org/fhir/, which does not
#: resolve (404). The IRIs are identifiers and stay; only the documentation hyperlink is redirected.
FHIR_DOC = {
    "http://hl7.org/fhir/Condition": "https://hl7.org/fhir/R5/condition.html",
    "http://hl7.org/fhir/Medication": "https://hl7.org/fhir/R5/medication.html",
    "http://hl7.org/fhir/MedicationKnowledge": "https://hl7.org/fhir/R5/medicationknowledge.html",
}


def _fix_fhir_links(html: str) -> str:
    """Point <a href="http://hl7.org/fhir/X"> at the R5 page; the title attribute keeps the IRI."""
    for iri, page in FHIR_DOC.items():
        html = html.replace(f'href="{iri}"', f'href="{page}"')
    return html


def _dedupe_ids(html: str) -> str:
    """Make every id unique: later occurrences become `<id>-<n>`; the first keeps its name.

    pyLODE lists a functional datatype property in both "Datatype Properties" and
    "Functional Properties"; the live w3id rule targets the first, whose id stays the term name.
    Links inside the Functional Properties table of contents are repointed to the renamed copy.
    """
    seen: dict[str, int] = {}
    renamed: set[str] = set()

    def rename(m):
        i = m.group(1)
        seen[i] = seen.get(i, 0) + 1
        if seen[i] == 1:
            return m.group(0)
        renamed.add(i)
        return f'id="{i}-{seen[i]}"'
    html = re.sub(r'(?<![\w-])id="([^"]+)"', rename, html)
    m = re.search(r'<a href="#functionalproperties">.*?</ul>', html, flags=re.S)
    if m and renamed:
        block = re.sub(r'href="#([^"]+)"',
                       lambda k: f'href="#{k.group(1)}-2"' if k.group(1) in renamed else k.group(0),
                       m.group(0))
        html = html[:m.start()] + block + html[m.end():]
    return html


def _individuals_section(html: str, src: Path) -> str:
    """Document the named individuals that pyLODE only lists (as "Has Member" links).

    pyLODE (ontpub) links every individual from its class but renders no section for it, so the
    links dangle. Add one section, each entry carrying id = local name, then unwrap any link whose
    target still does not exist.
    """
    from rdflib import Graph, RDF, RDFS, OWL, URIRef
    from rdflib.namespace import SKOS
    g = Graph().parse(src)
    have = set(re.findall(r'\bid="([^"]+)"', html))
    want = []
    for a in dict.fromkeys(re.findall(r'href="#([^"]+)"', html)):
        if a in have:
            continue
        subj = [s for s in g.subjects(RDF.type, OWL.NamedIndividual)
                if isinstance(s, URIRef) and re.split(r"[/#]", str(s))[-1] == a]
        if subj:
            want.append((a, subj[0]))
    # individuals that no class links to (skos:ConceptScheme) would have no anchor at all
    for s in g.subjects(RDF.type, OWL.NamedIndividual):
        a = str(s)[len(SYNTHPKG_NS):]
        if (isinstance(s, URIRef) and str(s).startswith(SYNTHPKG_NS) and "/" not in a
                and a not in have and a not in [w[0] for w in want]):
            want.append((a, s))
    if want:
        def lit(s, p):
            v = g.value(s, p)
            return esc(str(v)) if v is not None else ""
        blocks = []
        for a, s in sorted(want, key=lambda x: x[0].lower()):
            types = ", ".join(sorted(esc(g.namespace_manager.normalizeUri(t)) for t in g.objects(s, RDF.type)
                                     if t != OWL.NamedIndividual))
            rows = f"<tr><th>IRI</th><td><code>{esc(str(s))}</code></td></tr>"
            if types:
                rows += f"<tr><th>Type</th><td>{types}</td></tr>"
            if lit(s, RDFS.comment):
                rows += f"<tr><th>Description</th><td><p>{lit(s, RDFS.comment)}</p></td></tr>"
            if lit(s, SKOS.note):
                rows += f"<tr><th>Note</th><td><p>{lit(s, SKOS.note)}</p></td></tr>"
            blocks.append(f'<div class="property entity" id="{esc(a)}"><h3>{lit(s, RDFS.label) or esc(a)}'
                          f'<sup class="sup-ni" title="OWL Named Individual">ni</sup></h3>'
                          f'<table>{rows}</table></div>')
        section = ('<div class="section" id="namedindividuals"><h2>Named Individuals</h2>'
                   + "".join(blocks) + "</div>\n      ")
        html = html.replace('<div id="namespaces">', section + '<div id="namespaces">', 1)
        toc = '<li><h4><a href="#namedindividuals">Named Individuals</a></h4></li>\n        '
        html = re.sub(r'(<li>\s*<h4>\s*<a href="#namespaces">)', lambda m: toc + m.group(1), html, count=1)
    have = set(re.findall(r'\bid="([^"]+)"', html))
    return re.sub(r'<a href="#([^"]+)">([^<]*)</a>',
                  lambda m: m.group(0) if m.group(1) in have else m.group(2), html)


def _postprocess_pylode(html_path: Path, src: Path) -> None:
    html = html_path.read_text(encoding="utf-8")
    html = _dedupe_ids(html)
    html = _individuals_section(html, src)
    html = _fix_fhir_links(html)
    html = html.replace("github.com/rdflib/pyLODE/release/3.6.1", "github.com/RDFLib/pyLODE")  # release URL is a 404
    html_path.write_text(html, encoding="utf-8")


def _fix_widoco_links(html_path: Path) -> None:
    """Repoint dead links: annotation properties live on the pyLODE page, FHIR classes on hl7.org/R5."""
    html = html_path.read_text(encoding="utf-8")
    html = re.sub(r'href="(reportedUnit|termStatus|lifeDomain)"', r'href="../index.html#\1"', html)
    html = _dedupe_ids(html)
    html = _fix_fhir_links(html)
    html_path.write_text(html, encoding="utf-8")


def _link_widoco(html_path: Path) -> None:
    """Insert a relative link to the WIDOCO docs right after the pyLODE <h1>."""
    html = html_path.read_text(encoding="utf-8")
    link = ('<p class="widoco-link"><a href="widoco/index-en.html">'
            'Alternative documentation (WIDOCO)</a></p>')
    html = re.sub(r"(</h1>)", r"\1" + link, html, count=1)
    html_path.write_text(html, encoding="utf-8")


def build_docs() -> list[str]:
    """Regenerate the pyLODE documentation. Requires `pip install pylode`."""
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        for src, dst in GENERATED_DOCS.items():
            target = REPO / "docs" / "w3id" / dst
            psrc = _pylode_source(REPO / src, Path(tmp))
            r = subprocess.run([sys.executable, "-m", "pylode",
                                str(psrc),
                                "-p", "ontpub", "-o", str(target)],
                               capture_output=True, text=True)
            if r.returncode != 0:
                out.append(f"pylode failed for {src}: {r.stderr.strip()[:200]}")
                continue
            if dst == "index.html":
                _link_widoco(target)
                out.append("  anchors: " + "; ".join(_stable_anchors(target)))
            _postprocess_pylode(target, REPO / src)
            out.append(f"  {src} -> docs/w3id/{dst}")
    return out


def build_widoco(jar: Path) -> list[str]:
    """Regenerate the WIDOCO documentation in docs/w3id/widoco/ (needs Java 17+)."""
    if not jar.is_file():
        return [f"WIDOCO jar not found: {jar} (see docs/MAINTENANCE.md)"]
    outdir = REPO / "docs" / "w3id" / "widoco"
    work = REPO / "tools" / "widoco-out"  # WIDOCO nests its output in <outFolder>/doc
    shutil.rmtree(work, ignore_errors=True)
    r = subprocess.run(["java", "-Xmx2g", "-jar", str(jar),
                        "-ontFile", str(REPO / "ontology/synthpkg.ttl"),
                        "-outFolder", str(work), "-rewriteAll",
                        "-getOntologyMetadata", "-webVowl", "-uniteSections",
                        "-lang", "en"], capture_output=True, text=True)
    if r.returncode != 0:
        return [f"widoco failed: {(r.stderr or r.stdout).strip()[-300:]}"]
    shutil.rmtree(outdir, ignore_errors=True)
    shutil.copytree(work / "doc", outdir)
    shutil.rmtree(work)
    _add_external_note(outdir / "index-en.html")
    _fix_widoco_header(outdir / "index-en.html")
    _fix_widoco_links(outdir / "index-en.html")
    return ["  ontology/synthpkg.ttl -> docs/w3id/widoco/index-en.html"]


def differences() -> list[str]:
    out = []
    for src, dst in PUBLISHED.items():
        s, d = REPO / src, REPO / "docs" / "w3id" / dst
        if not d.exists():
            out.append(f"{dst}: not published")
        elif s.read_bytes() != d.read_bytes():
            out.append(f"{dst}: differs from {src}")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true",
                    help="report drift without copying")
    ap.add_argument("--docs", action="store_true",
                    help="also regenerate the pyLODE HTML documentation")
    ap.add_argument("--widoco", action="store_true",
                    help="also regenerate the WIDOCO documentation (needs a WIDOCO jar)")
    ap.add_argument("--widoco-jar", default=os.environ.get("WIDOCO_JAR", str(DEFAULT_WIDOCO_JAR)),
                    help="path to the WIDOCO jar-with-dependencies (default: $WIDOCO_JAR or tools/)")
    args = ap.parse_args(argv)

    diffs = differences()
    if args.check:
        for d in diffs:
            print("  " + d)
        print("w3id copies are current" if not diffs
              else f"{len(diffs)} file(s) out of date - run without --check")
        return 1 if diffs else 0

    (REPO / "docs" / "w3id").mkdir(parents=True, exist_ok=True)
    for src, dst in PUBLISHED.items():
        shutil.copyfile(REPO / src, REPO / "docs" / "w3id" / dst)
        print(f"  {src} -> docs/w3id/{dst}")
    if args.docs:
        for line in build_docs():
            print(line)
    if args.widoco:
        for line in build_widoco(Path(args.widoco_jar)):
            print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
