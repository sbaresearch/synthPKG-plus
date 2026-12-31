# SynthPKG+ v1.0

SynthPKG+ generates, refines and evaluates synthetic personal knowledge graphs (*SynthPKG+: Generating, Refining and Evaluating Synthetic Personal Knowledge Graphs*). SynthPKG+ v1.0 holds the code, the ontology, two datasets and the scripts that reproduce the paper's numbers.

## What is included

- The generator (`privpkg/`) and the viewer.
- The ontology and SHACL shapes (`ontology/`), with the ontology document at https://w3id.org/synthpkg-plus/ (live). The added terms are written `plus:` for that namespace, while the data keep `https://w3id.org/synthpkg/`.
- The study code and results (`experiments/make/`) and the claims file `docs/paper-claims.json` (790 claims: 721 reproduced, 4 out of scope, 46 withheld, 13 timing, 6 not reproducible offline).
- Reproduce scripts (`scripts/reproduce/`). They run offline at $0 and use no API key.

## The two datasets (`datasets/`)

- **PKG-100.zip**: 100 personas, with 17 life domains (about 11.3 million statements).
- **PKG-6x4.zip**: 6 people with 4 histories each (rule-based or LLM-assisted planning, before and after LLM-guided refinement), used for the refinement experiments.

Check them against `data/SHA256SUMS`: `scripts/reproduce/download_data.sh` does this and unpacks them into `data/`.

## Limitations

- The PKG-100 generator is frozen. The code is run as it was, and it is checked by hash.
- The travel graphs (Supplement S6) are not regenerated. The released graphs are used.
- Calendar comparison (Supplement S2), S1 to S3: the regenerated digests differ from the shipped digests.
- `controlled.sh` domain_check: the triple count drifts. This is noted in the README.
- The frozen reproduction zip contains one `/Users/` path string (`make-study/paired_long/pipeline/package.py`). It is historical metadata in a hash-pinned source file and was not edited.
- The dataset zips were rebuilt once to correct documentation and licence metadata only: the checksum list in `PKG-100.zip` now lists just the files next to it, and the CITATION, LICENSE-DATA, RESULTS and README files and the ontology README inside the archives match the current repository and paper. The ontology README inside the archives describes the frozen `synthpkg.ttl` (2,321 triples); the repository's current ontology adds `synthpkg:lifeDomain` (2,417 triples). See `datasets/README.md`. Data, graphs, result tables, stored responses and every hash-pinned source or ontology file are byte-identical to before. `synthpkg.ttl` and `privpkg/config/generation.yaml` stay frozen, so they still carry two historical strings (a DOI link and old experiment paths in comments).
- The human assessment was run with two evaluators (30 items each). The paper reports the results. The evaluator-facing protocol is in `experiments/make/human_review/`. The answer key, the forms and the individual responses are not part of the repository because they contain the reference answers, so these numbers cannot be recomputed from public files. Its 46 claims are marked `withheld`.
- The generated data writes the terms added by SynthPKG+ in the `synthpkg:` namespace (https://w3id.org/synthpkg/); `plus:` (https://w3id.org/synthpkg-plus/) is the namespace the paper uses for them.
- Known issue (inherited from upstream): `tests/test_ontology_quality.py::test_functional_matches_shacl_maxcount_1` fails, because `travelDeparture` and `travelReturn` have `sh:maxCount 1` in `ontology/shapes.ttl` but are not `owl:FunctionalProperty`. The ontology is frozen (2,417 triples), so it is left as is.
- Web-size portraits of the six people (generated with gpt-image-2) are included in `assets/portraits/`. `scripts/make_portraits.sh` regenerates them (paid, about $0.30 to $1.20, asks first).

## Licence

Code: MIT. Data and ontology: CC-BY-4.0, with third-party terms in `LICENSE-DATA`. Copyright holder of the code: SBA Research gGmbH.
