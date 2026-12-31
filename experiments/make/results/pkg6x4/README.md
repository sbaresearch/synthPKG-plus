# SynthPKG+ paired longitudinal pipeline

This run contains six fictional people from Austria, Germany and France, each observed from January 2024 through December 2026. Each person has two independently planned histories with the same profile, seed and specified transitions. Each history has two versions, before and after revision. There are 24 RDF datasets, representing six people. Each N-Quads file contains the observed records, private facts, background data and benchmark annotations.

## Release files

Download PKG-6x4-coordinated.zip for the 24 graphs, or extract PKG-6x4-reproduction.zip into its own folder for offline replay. Both contain the same observations. The paths below refer to the extracted reproduction folder. The CSV files are also available directly alongside the archives.

## Reproduce the current assessment

The two ZIPs above are frozen at 242e2a1 of the private upstream repository (see [docs/PROVENANCE.md](../../../../docs/PROVENANCE.md)). The tables in this directory supersede the archived batched judgments. All 24 graphs, 89 applied everyday decisions and ten rejected proposals are unchanged. Message and work or study meeting assessments are unchanged.

Use Python 3.14 with experiments/make/requirements.txt installed. From the repository root, choose a new output directory and run

    bash run-study.sh --assess --out runs/assessment-replay

(`run-study.sh` at the repository root runs `scripts/reproduce/download_data.sh` first if the data is missing, then calls `experiments/make/run-study.sh`.)

This command checks both input archive digests and all 24 graph hashes, rebuilds the comparison prompts from the frozen histories and looks up the exact saved responses from `assessment/responses.zip` (created by `scripts/reproduce/download_data.sh`; the file is shipped in `datasets/PKG-6x4.zip`). It needs no credentials or network. It regenerates the current history, edits, controls, comparisons, summary and cost tables. A missing response stops replay. To test the code, use `bash experiments/make/run-study.sh --tests`.

### What changed

The initial assessment grouped decisions and identical controls in a prompt, which could reveal information about another comparison. It omitted shopping history. We now compare each everyday decision separately in both orders with GPT-6.3 Astra. An identical control has only one distinct ordering. We omit other changed attributes of the same activity, format both time choices alike and show earlier occurrences when assessing start times. Seller comparisons use original online orders strictly before the first order under review, grouped by seller and category. They omit the target group. The [comparison table](assessment/comparisons.csv) records the first, corrected and restricted judgments, the evidence and model explanations. Key together person, mode and key (seq in edits.csv). The terms before and after mean the judge preferred the original and revised version, respectively.

Of 89 everyday decisions, the model favoured 65 revisions and 17 originals. Five comparisons lacked evidence, one was tied and one changed with presentation order. All 24 identical pairs were judged equal. The initial batched assessment favoured 50 revisions and three originals. These are exploratory model judgments on six people. A clearer preference in either direction is a change in measurement.

Our first isolated comparison restricted prior evidence to orders left unchanged. That excluded evidence of previous use of the original retailer in 17 cases. Under this restriction the model preferred 19 of 28 retailer changes and no originals. We then used all strictly earlier original orders to avoid selecting evidence on the basis of later edits. The model favoured nine changes, 16 originals and was uncertain in three cases. This is the primary assessment. The restricted results are a sensitivity analysis. Identical requests share a response.

### Cost and time

The [cost table](run-cost.csv) prices one request per final task at the recorded input and output token rates, including stored responses as fresh requests. The main analysis uses 529 generation, 292 refinement and 296 assessment requests (1,117 in total, USD 10.53). It replaces 24 superseded batches with 202 individual requests. Cumulative response time was 3,757.6 seconds. These times sum individual requests that can run concurrently. They do not measure elapsed time for an end-to-end live run.

The restricted comparison adds 47 distinct requests (USD 0.74), bringing both analyses to 1,164 requests and USD 11.26 before rounding components. Across both assessment passes the 249 distinct new requests cost USD 3.50 at the study rates. Do not add that amount to the main estimate. The original archive's meter.py, usage.csv and run-cost.csv describe the prior run only.

## Read the frozen archive

* In the data archive open long03/LLM/before.nq and long03/LLM/after.nq for the French parent. The reproduction archive retains the longer internal path runs/pkg6-coordinated/long03/LLM/long03/.
* results/history.csv gives one row per person and planning method. results/graphs.csv contains the hashes, graph sizes and SHACL counts. results/transitions.csv compares identical time windows with and without each change, prior to refinement. The controls hold the seed and profile fixed.
* results/messages.csv and results/calendar.csv record the first reviews. results/edits.csv lists every proposal from the broader review, including the reasons for rejected proposals. One decision can affect many events. The source keys refer to review-input.json in the corresponding reproduction folder. decisions.json includes affected record identifiers. results/controls.csv records identical alternatives in the broader review.
* results/comparison.csv compares the initial datasets against the previous generation run. Old and new timed counts measure overlaps between calls and timed events. The trip columns separately count flags during a multi-day travel span on departure day under the earlier check. A trip does not occupy every minute between its start and end. The two configuration hash lines represent the removal and addition of a single metadata value per dataset. The previous dataset is not needed to rerun this pipeline.
* results/usage.csv covers newly charged requests in this update, including rechecks. Identical planning and text requests used cached responses. This amount is not a forecast of the price of a fresh generation.

## Replay the original generation from the reproduction folder

These commands run from the repository root of this repository, which holds the same study code as the reproduction archive. They need the data from `bash scripts/reproduce/download_data.sh`. Use a POSIX shell and Python 3.14. The first two commands prepare an environment if needed.

    python3 -m venv .venv
    .venv/bin/python3 -m pip install -r experiments/make/requirements.txt
    bash experiments/make/run-study.sh --tests
    bash experiments/make/run-study.sh --verify
    bash experiments/make/run-study.sh --cases 3
    bash experiments/make/run-study.sh

Verification checks the serialized graphs against their saved checksums and audit results and rebuilds the summary tables. The last two commands regenerate one person and all people respectively in runs/replay. A replay uses only recorded responses matching the exact request and fails on a cache miss. The source run stays separate. Use --out with a new directory for another run. --workers 2 controls parallelism. --start and --stop allow resuming a run by stage. Use --help for the list. An offline rule-only run can stop after native. For example, from the root of the unpacked `PKG-6x4-reproduction.zip` (the file `example.yaml` is only in that archive) run

    bash run-study.sh --config example.yaml --out runs/one-year --stop native

Copy experiments/make/config/longitudinal.yaml for another cohort. Set observation dates, profiles, locales, seeds, initial conditions, dated transitions and generation settings. Remove or update the optional illustration when changing the cohort. The dated generator validates these inputs. Default call-placement settings are in privpkg/config/generation.yaml under communication. For genuinely different model inputs, new provider responses are necessary. Enable them explicitly with --live and --limit in USD using the required provider credentials in your environment. Offline is the default. Do not store credentials in the configuration. The recorded model snapshots and allowed actions are those of this study. Model access and pricing may change.

## Interpretation

Both methods use the generator for RDF construction and an LLM for selected text. In Rule the generator plans activities. In LLM a model proposes routines, trips, illness and calendar activities subject to the generator's constraints. The last scheduling step places conflicting calls in same-day free intervals. A professional contact's office hours can affect the preferred interval. Unplaceable calls remain visible and are counted. The refiner cannot claim these changes.

The first review concerns messages, meeting arrangements and continuity of correspondence. The broader review covers other activities and their companions, times, linked visits and messages, purchases and new routines grounded in the history. It can abstain. A separate model compares alternatives in both presentation orders after the edits have been applied. “After” and “before” require agreement in both orders. “Uncertain” and “disagreement” have no winner. The model's preferences do not establish that behaviour reflects real populations. A proposed addition can be plausible even if the original contained no factual error.

A fresh run writes stage logs and results to its output directory. Review the saved decisions, linked records, exclusions and uncertainties before using the metrics. The legacy experiment modules included as dependencies are not the entry point for this run.
