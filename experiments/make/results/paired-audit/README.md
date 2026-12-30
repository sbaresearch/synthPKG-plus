# Message timing and trip purchases in the matched histories

These post hoc checks use the frozen [twelve-person comparison](../confirmation12/) and its [corrected RDF exports](../rdf-validation/). They reuse all 24 histories without generating new records, requesting model responses or changing the study scores.

## Reproduce the four tables

Run from the repository root with the dependencies in [requirements.txt](../../requirements.txt). The first two commands after the environment settings reconstruct the original comparison and correct its RDF representation. If these outputs already exist, reuse their paths in the last command.

~~~sh
export PYTHONPATH="$PWD/synthpkg:$PWD/make-study"
export SYNTHPKG_NO_DOTENV=1 SYNTHPKG_ALLOW_NO_OSM=1
python make-study/replay_confirmation.py runs/confirmation-replay
python make-study/revalidate_rdf.py runs/confirmation-replay runs/corrected
python make-study/paired_audit.py runs/confirmation-replay runs/corrected runs/paired-audit-check
~~~

Compare the new tables with the archived values.

~~~sh
for f in histories.csv stages.csv trip-purchases.csv matched-evidence.csv; do
    diff -u "make-study/results/paired-audit/$f" "runs/paired-audit-check/$f" || exit 1
done
~~~

## Reading the results

- [Histories](histories.csv) gives counts for each planner and persona. Divide initial_both by messages in each row to compare each matched pair. The share was higher under LLM planning (P) for ten personas and equal for two.
- [Stages](stages.csv) follows the same messages from the draft (schedule) through the shared writer (raw), the check of record types (typed), generation safeguards (initial) and standard refinement (revised). The column both counts a message when the parser extracts one distinct date and one distinct start time matching its meeting. In the initial graphs, 36 of 526 S messages and 198 of 273 P messages met this criterion. The drafts already differed. The measure depends on the wording and parser as well as the information present.
- [Trip purchases](trip-purchases.csv) lists every explicit purchase-to-trip link among 391 purchases. The audit compares the transaction timestamp with the departure and return, including both endpoints in the trip. All 24 linked S purchases were advance fares by design. Of 33 linked P purchases, 22 preceded departure, eight occurred during the trip and three followed the return. Timing alone cannot establish whether a link is incorrect.
- [Matched evidence](matched-evidence.csv) reports the change in net factual repairs per 100 original messages when the model also receives the calendar (B) compared with messages alone (A). The calculation averages the two planners for each persona, including unchanged histories. These are model judgments. The [frozen report](../confirmation12/report/) contains the original scores and bootstrap intervals.

The [audit script](../../paired_audit.py) checks the stored drafts, messages, timestamps and purchase links against the replay, the [writer diagnostics](../confirmation-diagnostics/texts.csv) and the corrected RDF.
