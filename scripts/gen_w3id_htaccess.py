#!/usr/bin/env python3
"""Write the two w3id rule sets for the SynthPKG+ release into docs/w3id/.

Extension terms = classes/properties in ontology/synthpkg.ttl under
https://w3id.org/synthpkg/ that the v1.0 ontology (--v1 FILE) does not declare.
Output: htaccess-synthpkg-plus.txt (new folder) and htaccess-synthpkg-proposed.txt
(change to the existing synthpkg folder). Both are submitted to perma-id/w3id.org.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rdflib import Graph, RDF, OWL, RDFS, URIRef

REPO = Path(__file__).resolve().parent.parent
NS = "https://w3id.org/synthpkg/"
PAGES = "https://sbaresearch.github.io/synthPKG-plus/w3id/"
# pyLODE derives the anchor id from the label for some terms (synthpkg:kind is labelled
# "scenario category"; synthpkg:lifeDomain, an annotation property, gets a lower-case id).
ANCHOR = {"kind": "scenariocategory", "lifeDomain": "lifedomain"}
KINDS = {OWL.Class, RDFS.Class, OWL.ObjectProperty, OWL.DatatypeProperty,
         OWL.AnnotationProperty, RDF.Property, OWL.NamedIndividual}


def terms(path: Path) -> set[str]:
    g = Graph().parse(path)
    return {str(s)[len(NS):] for s, _, o in g.triples((None, RDF.type, None))
            if o in KINDS and isinstance(s, URIRef) and str(s).startswith(NS)
            and "/" not in str(s)[len(NS):] and str(s)[len(NS):]}


def plus_rules() -> str:
    special = "".join(
        f"RewriteRule ^{k}$ {PAGES}index.html#{v} [R=303,NE,L]\n" for k, v in ANCHOR.items())
    return f"""# w3id.org/synthpkg-plus  (new folder: synthpkg-plus/.htaccess)
# SynthPKG+ ontology document. The v1.0 terms are in https://w3id.org/synthpkg/; the terms added in
# SynthPKG+ (plus:) are in the proposed namespace https://w3id.org/synthpkg-plus/.
Options +FollowSymLinks
RewriteEngine on

# Version IRI -> versioned Turtle
RewriteRule ^1\\.0$ {PAGES}synthpkg-plus.ttl [R=303,L]

# Term IRIs (https://w3id.org/synthpkg-plus/<Term>) -> anchor in the HTML documentation
{special}RewriteRule ^([A-Za-z][A-Za-z0-9_]*)$ {PAGES}index.html#$1 [R=303,NE,L]

# Root: Turtle / RDF for machines, HTML for everything else
RewriteCond %{{HTTP_ACCEPT}} text/turtle [OR]
RewriteCond %{{HTTP_ACCEPT}} application/rdf\\+xml
RewriteRule ^$ {PAGES}synthpkg-plus.ttl [R=303,L]
RewriteRule ^$ {PAGES}index.html [R=303,L]
"""


def proposed_rules(ext: list[str]) -> str:
    alt = "|".join(ext)
    special = "".join(
        f"RewriteRule ^{k}$ {PAGES}index.html#{v} [R=303,NE,L]\n" for k, v in ANCHOR.items() if k in ext)
    if special:
        alt = "|".join(e for e in ext if e not in ANCHOR)
    return f"""# w3id.org/synthpkg  (PROPOSED change to the existing synthpkg/.htaccess)
# Keep every existing rule as it is (the terms that already resolve keep resolving). Change only
# the root, and add the extension terms. This proposal contains no rule that points to another repository.
# Extension terms = {len(ext)} terms added in SynthPKG+ (plus:), absent from v1.0.
Options +FollowSymLinks
RewriteEngine on

# NEW: extension terms (used in SynthPKG+ data IRIs) -> anchor in the SynthPKG+ docs
RewriteRule ^({alt})$ {PAGES}index.html#$1 [R=303,NE,L]
{special}
# CHANGED: root shows the same landing page as https://w3id.org/synthpkg-plus/
RewriteCond %{{HTTP_ACCEPT}} text/turtle [OR]
RewriteCond %{{HTTP_ACCEPT}} application/rdf\\+xml
RewriteRule ^$ {PAGES}synthpkg-plus.ttl [R=303,L]
RewriteRule ^$ {PAGES}index.html [R=303,L]

# KEEP (unchanged): the existing per-term rules and the existing /1.0 rule, as they are today.
"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--v1", required=True, help="v1.0 ontology/synthpkg.ttl")
    a = ap.parse_args()
    ext = sorted(terms(REPO / "ontology/synthpkg.ttl") - terms(Path(a.v1)))
    out = REPO / "docs" / "w3id"
    (out / "htaccess-synthpkg-plus.txt").write_text(plus_rules())
    (out / "htaccess-synthpkg-proposed.txt").write_text(proposed_rules(ext))
    print(f"{len(ext)} extension terms")
    return 0


if __name__ == "__main__":
    sys.exit(main())
