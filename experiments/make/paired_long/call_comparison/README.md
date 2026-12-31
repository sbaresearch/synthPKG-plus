# PKG-6×4 call timing comparison

> Development material, not reported in the paper. Its models and S/P comparison differ from the PKG-6×4 study of the paper.

This comparison tests one part of cross-domain refinement. For each of six fictional people we used the saved three-year rule-planned and LLM-planned histories. The planning method is distinct from the method used to reschedule calls. No people, schedules or model edits were regenerated.

## Reference point and alternatives

We start just before cross-domain refinement, after earlier message and calendar changes. The set of calls overlapping timed activities is identical to the set in the corresponding initial graphs. Calls count once per history. These are recorded phone interactions, including incoming and outgoing calls. Overlaps with other timed activities can be plausible. We do not interpret every overlap as an error.

The comparison uses the original candidate generator. It considers the same day from 08:00 to 21:00, in 15-minute steps, keeping up to six closest alternatives. Duration is rounded up to whole minutes for scheduling. Other recorded calls, scheduled activities and linked journeys block alternatives, including a five-minute buffer. The original conflict measure excludes commute events. A calendar entry for a trip can block a whole day, even though someone travelling can make calls.

* Nearest-time rule. For each overlapping call, choose the offered time with the smallest absolute displacement from the recorded start. Break exact ties in favour of the earlier time. Process calls chronologically, use the identifier to break a tie and reserve each new allocation. Retain the call when no alternative remains.
* LLM-guided. Reuse the approved changes from the earlier cross-domain run. The models could leave a call in place. The code verifies the times against the published before and after records and checks the candidate lists against the original request inputs.
* For both alternatives we change only the call start times in the same graph. All other RDF is kept fixed. This isolates call timing from unrelated changes to activities or retailers. The validation checks re-read the graph, compare every changed statement, test new collisions and run the longitudinal audit and SHACL checks. No alternative removes a call.

## Assessment

For each call where the alternatives differ, GPT-6.3 Astra compared the two proposed times in both presentation orders. It received the same profile, day, calendar, contact role, direction and duration for both options. It did not receive the method labels, original time, list of available slots or editor reasoning. An answer must be the same in both orders to count. The other outcomes are equal plausibility, insufficient information or disagreement between orders. Each history has two additional identical control pairs. Cases in which both methods produced the same time are counted separately.

The comparison distinguishes deciding whether to move a call from choosing between two new times. Interpret both descriptively. Calls are clustered in twelve histories from six personas and the same underlying call may occur in both planning variants. The model's judgment is a proxy for plausibility. Actual contact availability was not observed. This test does not measure other refinement operations.

## Files

* histories.csv and groups.csv give per-history, per-person, pooled and stratified counts. The first grouping in groups.csv separates the four situations. The final rows exclude cases with equal absolute displacement as a sensitivity check. All displacement statistics use absolute minutes. Means and medians are conditional on moving the call.
* calls.csv gives every overlapping call, alternatives and the two judgments. The start field gives the recorded time. The rule and llm fields show each final choice. The outcome same means both methods selected an identical time. The outcome equal means the model saw different times and found both equally plausible in both orders.
* controls.csv, validation.csv, totals.json and usage.csv provide the additional checks, hashes and metered assessment expenditure. Rule allocation uses no API. The LLM decisions were made in shared requests covering multiple types of changes in the previous run. A separate per-call refinement price cannot be recovered.
* The reproduction archive includes the source graphs, both call-only alternatives, comparison code, configuration, cached model responses, test results and ledgers. Everything in the runs directory is synthetic study material.

## Running offline

Use a working copy of the archive and Python 3.14 with experiments/make/requirements.txt installed. From the archive root set the environment below. The first three commands after the exports check the results, test the code and replay the recorded judgments. The remaining commands rebuild the graphs and validation. No live calls are enabled.

    export PYTHONPATH="$PWD:$PWD/experiments/make"
    export SYNTHPKG_NO_DOTENV=1 SYNTHPKG_ALLOW_NO_OSM=1
    export LONG_CALL_INPUT="$PWD/runs/pkg6-full"
    export LONG_BATCH_DIR="$PWD/runs/pkg6-calls"
    python3 -m paired_long.call_comparison.report replay
    python3 -m pytest -q experiments/make/paired_long/call_comparison/test_calls.py experiments/make/paired_long/full/test_full.py
    python3 -m paired_long.call_comparison.run judge --workers 2
    python3 -m paired_long.call_comparison.run baseline --workers 2
    python3 -m paired_long.call_comparison.run validate --workers 2
    python3 -m paired_long.call_comparison.report rebuilt
