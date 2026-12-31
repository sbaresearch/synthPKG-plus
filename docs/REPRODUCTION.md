# Reproduction notes

Detailed notes for [Reproduce the paper](../README.md#reproduce-the-paper). Run `bash scripts/reproduce/download_data.sh` first. Some labels below ("Supplement S1" and so on) refer to the supplementary material of the paper, which is not part of the main text.

## Scripts, claim counts and timings

| Script | Paper section | Expected | Needs data/ | Time |
|---|---|---|---|---|
| `competency_questions.sh` | Competency question coverage and semantic consistency; Supplement S1 (PKG-100 and the four-person test scenario) | 150 claims PASS | yes | ~16 min |
| `daily_life_changes.sh` | Changes in daily life across three years | 105 claims PASS | yes | ~7 min |
| `refinement.sh` | Effects of LLM-guided refinement | 208 claims PASS | yes | ~7 min |
| `ontology.sh` | Supplement S1: ontology counts and SynthPKG v1.0 compatibility checks (needs Java) | 53 claims PASS | yes | ~6 min |
| `controlled.sh` | Supplement S2: controlled experiments | 32 claims PASS | yes | ~20 s |
| `calendar_comparison.sh` | Supplement S2: calendar comparison | 29 claims PASS | yes | ~225 s |
| `scheduling.sh` | Supplement S3: scheduling experiment | 45 claims PASS | yes | ~71 s |
| `travel.sh` | Supplement S6: travel duration and destination | 57 claims PASS | yes | ~10 s |
| `costs.sh` | Computational requirements | 42 claims PASS | yes | ~16 s |
| `all.sh` | everything above | all PASS | yes | ~50 min |

All scripts are in [`scripts/reproduce/`](../scripts/reproduce/). Each takes `--help`. `make reproduce` runs `all.sh`: it runs every script in turn, keeps going after a failure and prints one table. It ends with `ALL PASS` (exit 0), `PASS WITH SKIPS` (exit 2, for example no Java) or `SOME FAILED` (exit 1). Claim identifiers such as `E3-205` in [`docs/paper-claims.json`](paper-claims.json) are internal IDs of this repository; the paper does not use them. Set `REPRO_REUSE=1` to reuse the intermediate runs of an earlier call (scripts that build them). The expected numbers are in [`scripts/reproduce/expected/`](../scripts/reproduce/expected/). They come from [`docs/paper-claims.json`](paper-claims.json) (readable version: [`docs/paper-claims.md`](paper-claims.md), made by `python scripts/claims_to_md.py`).

### Re-run the assessment from the repository root

    bash run-study.sh --assess --out runs/recheck

`run-study.sh` at the repository root unpacks and verifies the datasets first if they are missing (offline, from `datasets/`), then replays the independent assessment of the PKG-6x4 histories from the stored model responses. It needs no key and no network and ends with `All six tables match the release.` The reproduction ZIP keeps the original run; the assessment directory has the corrected comparisons.

### Replay CQ12 (PKG-100)

CQ12 checks, with the private graph, that the same preference influenced both an activity and a purchase. After `bash scripts/reproduce/download_data.sh`, from the repository root:

    PYTHONPATH=.:experiments/make python experiments/make/cq12_coverage.py --out cq12-replay.json
    cmp cq12-replay.json experiments/make/results/pkg-100-social/cq12-by-domain.json

The two files must be identical (CQ12a: 62 of 62; CQ12b: 66 of 88 individuals with an entertainment interest; of the other 22, 19 have no entertainment activity sharing a topic with a purchase and 3 match by coincidence). The analysis verifies the input hashes and uses the stored query rows in the reproduction archive. Use a new output filename for each replay. `competency_questions.sh` runs the same check. The datasets are described in [`datasets/README.md`](../datasets/README.md).



## What is and is not reproduced

- **PKG-100 comes from a frozen generator.** The PKG-100 numbers are recomputed with the generator snapshot shipped in `PKG-100-reproduction.zip` (checked by hash). The current code in `privpkg/` differs slightly and gives other histories. For example, it gives 45 in-person meetings where the paper has 41.
- **Travel graphs (Supplement S6) are not regenerated.** The frozen sources changed after the freeze. The statistics are recomputed from hash-pinned extracts of the trips.
- **Calendar-comparison histories (Supplement S2) differ in bytes.** The regenerated S1-S3 calendar histories do not have the same bytes as the shipped digests, because the generator version changed. The derived tables are equal to the references, and that is what the claims check.
- **controlled.sh domain counts.** A fresh `domain_check` run gives slightly different triple counts than the stored `domains.json`. The paper prints only the coverage, and the coverage is equal.
- **The human assessment was run** with two evaluators (30 items each), and the paper reports the results. The answer key and the individual responses are not part of the repository because they contain the reference answers, so these numbers cannot be recomputed from public files. Its 46 claims are marked `withheld`. The evaluator-facing protocol and the coordinator guide are in [`experiments/make/human_review/`](../experiments/make/human_review/); the key, the responses and the forms are withheld.
- **Some claims cannot be reproduced or compared offline from the shipped material** (6 claims, marked `unmapped`, class c): the ROBOT version in the text is pinned in `ontology.sh` but not machine-checked; the compatibility test on a regenerated export with corrected place links (E6-046, E1-037) is not shipped, because the shipped PKG-100 does not give the expected answers for queries 2, 4 and 5; the rent check for employment changes (E2-101) covers job changes only; and the income types behind the CQ4 shortfall (E1-026) are not recorded; and the cross-domain link count in PKG-100 (31 links between 27 pairs of domains, E6-056) cannot be recomputed, because no released file records which domain created each instance (an exploratory classification gives 44 links between 29 pairs). The eight SynthPKG v1.0 queries are run on PKG-100 by `ontology.sh`.
- **Timings are reported, not checked.** 13 timing claims (computational requirements) are printed, not compared. 4 further claims are out of scope (hardware description, the development case, repository links), and 46 claims about the human assessment are withheld (reported in the paper, inputs confidential).
- **LLM output** is not regenerated. The stored model responses are replayed. A fresh LLM run would give different text.

The full list of unchecked claims is in [`scripts/reproduce/expected/_not_checked.json`](../scripts/reproduce/expected/_not_checked.json).


