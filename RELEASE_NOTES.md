# SynthPKG+ v1.0

SynthPKG+ provides ontology-guided generation and LLM refinement of synthetic personal knowledge graphs. SynthPKG+ v1.0 holds the code, the ontology, two datasets and the scripts that reproduce the paper's numbers.

## What is included

- The generator (`privpkg/`) and the viewer.
- The ontology and SHACL shapes (`ontology/`), published at https://w3id.org/synthpkg-plus/.
- The study code and results (`experiments/make/`) and the claims file `docs/paper-claims.json` (775 claims: 717 reproduced, 2 out of scope, 40 withheld, 14 timing, 2 unmapped).
- Reproduce scripts (`scripts/reproduce/`). They run offline at $0 and use no API key.

## The two datasets (`datasets/`)

- **PKG-100.zip**: 100 personas across 17 domains (about 11.3 million statements).
- **PKG-6x4.zip**: 6 people with 4 histories each (rule-based or LLM-assisted planning, before and after LLM-guided refinement), used for the refinement experiments.

Check them against `data/SHA256SUMS`: `scripts/reproduce/download_data.sh` does this and unpacks them into `data/`.

## Limitations

- The PKG-100 generator is frozen. The code is run as it was, and it is checked by hash.
- The travel graphs (Supplement S6) are not regenerated. The released graphs are used.
- Calendar comparison (Supplement S2), S1 to S3: the digests drift from the paper.
- `controlled.sh` domain_check: the triple count drifts. This is noted in the README.
- The frozen reproduction zip contains one `/Users/` path string. It is historical metadata. The zip is hash-pinned and was not edited.
- The human assessment was run with two researchers (30 items each). The paper reports the results. The answer key and the individual responses are not part of the repository because they contain the reference answers, so these numbers cannot be recomputed from public files. Its 40 claims are marked `withheld`.
- SynthPKG+ terms keep the `synthpkg:` namespace (https://w3id.org/synthpkg/).
- Web-size portraits of the six people (generated with gpt-image-2) are included in `assets/portraits/`. `scripts/make_portraits.sh` regenerates them (paid, about $0.30 to $1.20, asks first).

## Licence

Code: MIT. Data and ontology: CC-BY-4.0, with third-party terms in `LICENSE-DATA`. Copyright holder of the code: SBA Research gGmbH.
