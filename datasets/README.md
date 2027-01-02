# Datasets

This folder holds the two dataset archives of SynthPKG+ v1.0. They are checked against [`data/SHA256SUMS`](../data/SHA256SUMS) and unpacked by `scripts/reproduce/download_data.sh`. This page is also the reproduction guide for the two archives.

| Archive | Size | SHA-256 |
|---|---|---|
| `PKG-100.zip` | 84 MB | `02c69ec174400f6c5d656f9c4602ec8b9c0baa5dde96f79719190b2cf4a5153d` |
| `PKG-6x4.zip` | 101 MB | `e3ac7c26b306f192cc37d119a3cda2f6750582eb3819ad24d8b94ddba44ed2fa` |

## Use them

From the repository root:

    bash scripts/reproduce/download_data.sh

The script copies the archives into `data/`, stops on a checksum mismatch, unpacks them and links the large frozen files into `experiments/make/results/`. The inner archives are listed in [`data/SHA256SUMS-inner`](../data/SHA256SUMS-inner). To check by hand:

    (cd datasets && sha256sum -c ../data/SHA256SUMS)

## PKG-100.zip

100 fictional personas (Austria, January 2024 to December 2026, 17 life domains, about 11.3 million statements).

- `PKG-100/PKG-100.nq.gz`: the dataset (N-Quads, four named graphs).
- `PKG-100/PKG-100-reproduction.zip`: the generator snapshot, the cohort and social settings, the record catalogue, per-person plans, queries, returned evidence, results and software versions. Its `README.md` has the commands to regenerate the dataset (mirrored in [`experiments/make/results/pkg-100-social/README.md`](../experiments/make/results/pkg-100-social/README.md)).
- `PKG-100/evidence/pkg100-release-traces.json`: traces of the initial release, used for the paired CQ check.
- `PKG-100/SHA256SUMS`: checksums of the three files above (not of the inner files of the reproduction archive).

CQ12 replay: see [docs/REPRODUCTION.md](../docs/REPRODUCTION.md#replay-cq12-pkg-100).

## PKG-6x4.zip

Six people with four histories each (rule-based or LLM-assisted planning, before and after LLM-guided refinement), 24 graphs.

- `PKG-6x4/PKG-6x4-coordinated.zip`: the 24 released graphs.
- `PKG-6x4/PKG-6x4-reproduction.zip`: frozen code, configuration, stored model responses and result tables for offline replay.
- `PKG-6x4/assessment/responses.zip`: the stored responses of the independent assessment (linked by `download_data.sh`). Replay with `bash run-study.sh --assess --out runs/recheck` from the repository root.

## Known frozen leftovers

The archives were rebuilt once to correct documentation and licence metadata. Data, graphs, result tables, stored responses and every hash-pinned source or ontology file are unchanged. A few hash-pinned files inside the archives keep strings from the frozen snapshot, and are not edited:

- `synthpkg/ontology/synthpkg.ttl` carries a Zenodo DOI link and a version IRI from the frozen release.
- `synthpkg/privpkg/config/generation.yaml` has comments naming old experiment paths.
- Some frozen Python sources (`privpkg/*.py`) use the identifier `SynthPKG-60`; the package name of the frozen study code is unchanged.
- `generatorVersion` in the datasets and `experiments/make/results/timeline.json` (`version`) carry the build label `1.0+make.dev` of the frozen generator run; changing it would alter hash-pinned or recorded output.
- `owl:versionIRI` in `ontology/privpkg-config.ttl` and `ontology/calibration.ttl` ends in `1.0+make.dev`. It is kept because the live w3id redirect rules use these IRIs (see `docs/w3id/README.md`).
- One historical `/Users/` path string is in `make-study/paired_long/pipeline/package.py`.
- The frozen ontology snapshot (`synthpkg.ttl` inside the archives) has 78 classes, 96 object properties, 132 datatype properties, 2 annotation properties and 2,321 triples. The current repository ontology adds `synthpkg:lifeDomain` (3 annotation properties, 2,417 triples).
