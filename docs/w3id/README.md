# w3id publication of the SynthPKG+ ontology

| Identity | IRI |
|---|---|
| Ontology IRI | `https://w3id.org/synthpkg-plus/` |
| Version IRI | `https://w3id.org/synthpkg-plus/1.0` |
| Term namespace (prefix `synthpkg:`) | `https://w3id.org/synthpkg/` (unchanged; all data, queries and code use it) |

Published files (GitHub Pages, `https://sbaresearch.github.io/synthPKG-plus/w3id/`): `index.html` (pyLODE landing page),
`widoco/` (WIDOCO 1.4.26), `synthpkg-plus.ttl` (the ontology), plus the config, calibration and SHACL modules.
Regenerate with `python scripts/sync_w3id.py --docs --widoco` (the WIDOCO jar is downloaded to `tools/`, git-ignored;
sha256 `6cb1efc20c213206bb2bcf0591a8c73c16c64765acb8ad411225e619b5d77b66`).

## What to submit to perma-id/w3id.org

1. New folder `synthpkg-plus/.htaccess` = `htaccess-synthpkg-plus.txt` (root: HTML or Turtle by content negotiation;
   `/1.0`: versioned Turtle; `/<Term>`: anchor in the landing page).
2. Change to the existing `synthpkg/.htaccess` = `htaccess-synthpkg-proposed.txt`: the root shows the **same** landing
   page, and the 35 extension terms (new in SynthPKG+, e.g. `Period`, `Transition`) resolve under `/synthpkg/<Term>`
   to their anchors in the new docs. Every rule in the proposal points to the SynthPKG+ Pages only. The terms that
   already resolve under `/synthpkg/` are served by rules that exist today and are not repeated here, so they keep
   working without the proposal naming any other repository. The existing per-term rules were not readable here,
   so merge by hand and keep them.

Extension-term IRIs in the data stay `https://w3id.org/synthpkg/<Term>` for now; they are meant to move to
`https://w3id.org/synthpkg-plus/` in a future version. Until then the rule in item 2 makes them dereferenceable.
Regenerate the rule files with `python scripts/gen_w3id_htaccess.py --v1 <SynthPKG v1.0 synthpkg.ttl>`.
