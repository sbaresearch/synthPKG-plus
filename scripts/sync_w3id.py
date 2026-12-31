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
            r = subprocess.run([sys.executable, "-m", "pylode",
                                str(_pylode_source(REPO / src, Path(tmp))),
                                "-p", "ontpub", "-o", str(target)],
                               capture_output=True, text=True)
            if r.returncode != 0:
                out.append(f"pylode failed for {src}: {r.stderr.strip()[:200]}")
                continue
            if dst == "index.html":
                _link_widoco(target)
                out.append("  anchors: " + "; ".join(_stable_anchors(target)))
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
