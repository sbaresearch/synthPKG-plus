# SynthPKG+ paired longitudinal pipeline

This run contains six fictional people from Austria, Germany and France, each observed from January 2024 through December 2026. Each person has two independently planned histories with the same profile, seed and specified transitions. Each history has two versions, before and after revision. There are 24 RDF datasets, representing six people. Each N-Quads file contains the observed records, private facts, background data and benchmark annotations.

## Read the results

* In the data archive open long03/LLM/before.nq and long03/LLM/after.nq for the French parent. The reproduction archive retains the longer internal path runs/pkg6-coordinated/long03/LLM/long03/.
* results/history.csv gives one row per person and planning method. results/graphs.csv contains the hashes, graph sizes and SHACL counts. results/transitions.csv compares identical time windows with and without each change, prior to refinement. The controls hold the seed and profile fixed.
* results/messages.csv and results/calendar.csv record the first reviews. results/edits.csv lists every proposal from the broader review, including the reasons for rejected proposals. One decision can affect many events. The source keys refer to review-input.json in the corresponding reproduction folder. decisions.json includes affected record identifiers. results/controls.csv records identical alternatives in the broader review.
* results/comparison.csv compares the initial datasets against the previous generation run. Old and new timed counts measure overlaps between calls and timed events. The trip columns separately count flags during a multi-day travel span on departure day under the earlier check. A trip does not occupy every minute between its start and end. The two configuration hash lines represent the removal and addition of a single metadata value per dataset. The previous dataset is not needed to rerun this pipeline.
* results/usage.csv covers newly charged requests in this update, including rechecks. Identical planning and text requests used cached responses. This amount is not a forecast of the price of a fresh generation.

## Run from the reproduction folder

Use a POSIX shell and Python 3.14. Run these commands from the repository root. The first two prepare an environment if needed.

    python3 -m venv .venv
    .venv/bin/python3 -m pip install -r experiments/make/requirements.txt
    bash experiments/make/run-study.sh --tests
    bash experiments/make/run-study.sh --verify
    bash experiments/make/run-study.sh --cases 3
    bash experiments/make/run-study.sh

Verification checks the serialized graphs against their saved checksums and audit results and rebuilds the summary tables. The last two commands regenerate one person and all people respectively in runs/replay. A replay uses only recorded responses matching the exact request and fails on a cache miss. The source run stays separate. Use --out with a new directory for another run. --workers 2 controls parallelism. --start and --stop allow resuming a run by stage. Use --help for the list. An offline rule-only run can stop after native. For example, from the reproduction archive run

    bash experiments/make/run-study.sh --config example.yaml --out runs/one-year --stop native

Copy experiments/make/config/longitudinal.yaml for another cohort. Set observation dates, profiles, locales, seeds, initial conditions, dated transitions and generation settings. Remove or update the optional illustration when changing the cohort. The dated generator validates these inputs. Default call-placement settings are in privpkg/config/generation.yaml under communication. For genuinely different model inputs, new provider responses are necessary. Enable them explicitly with --live and --limit in USD using the required provider credentials in your environment. Offline is the default. Do not store credentials in the configuration. The recorded model snapshots and allowed actions are those of this study. Model access and pricing may change.

## Interpretation

Both methods use the generator for RDF construction and an LLM for selected text. In Rule the generator plans activities. In LLM a model proposes routines, trips, illness and calendar activities subject to the generator's constraints. The last scheduling step places conflicting calls in same-day free intervals. A professional contact's office hours can affect the preferred interval. Unplaceable calls remain visible and are counted. The refiner cannot claim these changes.

The first review concerns messages, meeting arrangements and continuity of correspondence. The broader review covers other activities and their companions, times, linked visits and messages, purchases and new routines grounded in the history. It can abstain. A separate model compares alternatives in both presentation orders after the edits have been applied. “After” and “before” require agreement in both orders. “Uncertain” and “disagreement” have no winner. The model's preferences do not establish that behaviour reflects real populations. A proposed addition can be plausible even if the original contained no factual error.

A fresh run writes stage logs and results to its output directory. Review the saved decisions, linked records, exclusions and uncertainties before using the metrics. The legacy experiment modules included as dependencies are not the entry point for this run.
