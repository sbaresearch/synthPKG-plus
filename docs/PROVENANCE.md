# Provenance

`experiments/make/` is the study code of the paper. The PKG-100 and PKG-6×4 reproduction archives contain the frozen code that produced the released data. `experiments/make/results/pkg-100-social/README.md` uses release paths.

PKG-100 and PKG-6×4 (the longitudinal path) record the run on each persona's `prov:Activity`, but they carry no `pkgc:` configuration description and no `BenchmarkInstance`. `synthpkg generate` writes both.

## Source commit

This release ports the domain tooling (`synthpkg domains new|check|remove`, `generate --without`, `docs/add-domain/`) and the ontology (`ontology/`) of the upstream branch `make-paper` at commit `ca8d2a5a` (the `synthpkg/` directory of that repository corresponds to the root of this one). It intentionally differs from it: there is no `validate` command, the dev-only scripts are dropped, the domain table lists 17 domains with groups, and `--llm-model` is required. The first release was built from `0a6b9863`; the changes between the two commits add the domain tooling, the split into 13 always-generated and 4 optional domains and the `synthpkg:lifeDomain` annotations. They do not touch the frozen data, the frozen results or the checksummed archives, which are unchanged.

Not taken over from `ca8d2a5a`: the upstream ontology header (the ontology IRI, version IRI and `skos:note` of this repository are kept) and the upstream wording of the documentation that refers to the study text.
