# PKG-100 with dated social links

This paired run uses 100 Austrian personas from January 2024 through December 2026. We regenerated the individual histories once with seed 20261227 and compared two ways of linking those same histories. The original policy reproduced the released dataset, including its uncompressed RDF checksum. The updated policy draws relationships between people with overlapping employment and checks the availability of both participants. Its probabilities are experimental settings. They do not estimate how frequently people interact in Austria.

The 102 eligible pairs had 104 periods of overlapping employment. The generator selected 51 periods across 50 distinct pairs. One pair worked together at two different employers. Of the 50 pairs, 46 shared meetings, two communicated only by email or telephone and two had no recorded interaction. Of the 154 meetings, 113 were online and 41 were in person with workplace evidence for both participants. The audit flagged possible overlaps with calls, journeys or visits for 99 of 532 original meetings and 0 of 154 updated meetings. Changing which meetings are shared can avoid these conflicts without repairing the underlying calendars. The comparison combines changes to selection, attendance and communication.

CQ2 checks a shared identifier and the relationship returned from the two calendars against the linking decisions. All 154 checks passed. The other eleven coverage rates were unchanged. CQ5 retrieved 41 further visits for 19 people. All 100 updated observed views passed SHACL after linking. These checks do not establish behavioural realism.

## Reproducing CQ12 (coverage table, CQ12a and CQ12b)

Use the repository checkout with the study dependencies installed and run `bash scripts/reproduce/download_data.sh` once. From the repository root run

    PYTHONPATH=.:experiments/make python experiments/make/cq12_coverage.py --out cq12-replay.json
    cmp cq12-replay.json experiments/make/results/pkg-100-social/cq12-by-domain.json

This read-only analysis verifies both input hashes, reads profile preferences and private motivation links from the frozen RDF, and reuses the observed SPARQL rows and generation catalogue stored in the reproduction archive. It checks each person's visible and confirmed evidence against the archived audit. It reports food and entertainment separately. The original archive preserves the initial joint analysis. Use a new output filename for each replay.

## Reproducing the original release

Run `bash scripts/reproduce/download_data.sh` from the repository root first. It verifies `datasets/PKG-100.zip` and unpacks `data/PKG-100/PKG-100-reproduction.zip`. Unpack that archive into its own folder and work from its root (the same commands are in the README inside the archive). The archive uses its own layout (`make-study/` and `synthpkg/`). Use Python 3.14 and allow about 10 GB of free space. No model or external service is required. The initial copy provides identical inputs for both policies.

    python3.14 -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements-lock.txt
    export PYTHONPATH="$PWD/synthpkg:$PWD/make-study"
    export PYTHONHASHSEED=0 SYNTHPKG_NO_DOTENV=1 SYNTHPKG_ALLOW_NO_OSM=1
    python -m pytest -q make-study/test_cohort*.py
    python make-study/cohort_generate.py runs/base --config make-study/config/pkg-100.yaml --workers 5
    cp -R runs/base runs/social
    python make-study/cohort_link.py runs/base
    python make-study/cohort_link.py runs/social --policy synthpkg/privpkg/config/social_temporal.yaml
    python make-study/cohort_views.py runs/social
    for dataset in base social
    do
        python make-study/cohort_check.py runs/$dataset --workers 4
        python make-study/cohort_cq.py runs/$dataset --workers 4
        python make-study/cohort_merge.py runs/$dataset $dataset.nq.gz
    done
    python make-study/cohort_verify.py runs/social reference
    python make-study/cohort_social_audit.py runs/base runs/social
    python make-study/cohort_pair_counts.py runs/social

The base policy reproduces the previous protocol, which ran individual SHACL checks before adding social links. The updated protocol includes the social additions in each observed view. Both policies receive the same separate shared-event and overlap audit. Compare the summary entries in social-audit.json with the corresponding files in comparison/base and reference. The reference directory retains the source manifest from the individual generation run and a separate replay manifest for the packaged source. Timings and checksums from the repeat linking run are in comparison/repeat. Generation, linking, validation and evaluation times were measured separately. Some stages ran concurrently.

In link-run.json, contacts counts selected employment intervals. Compare the output of cohort_pair_counts.py with pair-counts.json for the number of unique pairs.
