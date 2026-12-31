# Development matched rerun

> Development run, not the PKG-6×4 run reported in the paper. Kept for transparency.

The six synthetic personas cover 2024–2026. Each has a rule-based and an LLM-assisted history. For each history, before.nq and after.nq are the two versions of the expanded method. The comparison with the archived method is a separate comparison. The tenures, residences, seeds, original meeting decisions and control histories are held fixed. The 430 saved planning responses were replayed by request hash. The 36 unmodified graphs (two methods, three transition settings and six people) matched the archived files byte for byte.

## Changes

1. GPT-5.4 mini generated new drafts for the same 711 follow-ups and created invitations on the preceding weekday when that day fell within the current phase (703 meetings). The earlier writer required the meeting date in every follow-up. The new writer permits omission. The critic, editor and verifier can address usefulness as well as facts. The code checks recognised dates, times, platforms and venues. The accepted drafts remain subject to error.
2. Claude Opus 5.6 considered participants across related and recurring meetings, routine scheduling and social contact after career transitions. A time change is restricted to eligible online meetings on the same day, within three hours of the original time. Linked correspondence and dependent records restrict edits. For earlier contacts, repeated interactions and recent contact make a follow-up eligible. The model can also leave the history unchanged.
3. Claude Opus 5.6 judged message usefulness and consistency. GPT-6.3 Astra judged changed meeting choices and post-transition contact. Each judge saw both presentation orders, with no version labels. For time comparisons, three initial evaluations contained labelled hour summaries. They were superseded by assessments with A/B hour summaries in each order. Only the corrected assessments contribute to results. Computation costs include the superseded calls.

## Reading the results

- history.csv contains the twelve paired comparisons. original denotes the archived method. The head_to_head column compares the two final sets of meeting choices only. meeting_preference compares the revised choices with the initial choices in this run.
- graphs.csv identifies the 24 files, their hashes, seeds, graph sizes and validation outcomes. All 24 passed the applied SHACL constraints and record checks. No schedule overlaps were found. Validation cannot establish the accuracy of free text.
- judged_messages.csv contains all 207 changed texts, four seeded draft comparisons per history and 24 identical controls. The judge preferred all 48 new drafts for usefulness. Two of those drafts were also judged contradictory. Across the 207 edits, the judge preferred 22 revisions and two originals, found 175 ties and disagreed across presentation orders in eight cases. It identified 11 factual repairs and two new unsupported deadlines in previously consistent messages. These are counts among edits, not full-corpus accuracy.
- reviewed_messages.csv includes each flagged text with the proposed edit, verification and outcome. The 104 rejected changes comprise 26 automatic vetoes and 78 model vetoes. A further 66 proposals repeated the original text. For 1,037 messages the critic raised no concern.
- delayed_followups.csv checks a narrow failure mode after the experiment. It includes all 459 messages sent after the meeting day and flags the word “today” before the first full stop. Inspection of the flagged openings found 0 in the archive, 17 in the new drafts and 10 after revision. This check is exploratory and misses other forms of temporal error.
- activity_preferences.csv contains judgments with context and reasons. Across repeated occurrences, one decision may change several meetings. The judge preferred 34 of 37 participant changes, two of three timing decisions and seven of eight continuations. All 12 identical meeting controls and 24 text controls were rated equal. The post hoc comparison of final meeting choices favoured the new version in four histories and the archived version in two, with four ties, one unchanged history and one order disagreement. The judge saw the changes and their relevant context. It did not independently verify every activity.
- usage.csv records estimated incremental charges for 474 completed calls (USD 6.32). Cached planning calls and failed attempts with no returned usage are excluded. The earlier saved planning cost is recorded separately in totals.json.

These are results from model judgments on the same six development cases. The 24 graph files share six personas. The results cannot support a population estimate or a conclusion about human preference.

## Offline replay in the reproduction archive

Use a working copy of the archive with the dependencies in experiments/make/requirements.txt. The study used Python 3.14. Run from the directory with experiments/make and synthpkg. The source graphs and cached responses are included. The separate dataset archive contains the 24 expanded graph versions.

    export PYTHONPATH="$PWD:$PWD/experiments/make"
    export SYNTHPKG_NO_DOTENV=1 SYNTHPKG_ALLOW_NO_OSM=1
    export LONG_BATCH_DIR="$PWD/runs/pkg6-v3"
    python3 -m pytest -q experiments/make/paired_long/expanded/test_expanded.py experiments/make/test_paired_long.py experiments/make/test_longitudinal_config.py
    python3 -m paired_long.expanded.prepare
    python3 -m paired_long.batch --cases 1 2 3 4 5 6 --workers 2 --stages input native plan render daily
    for stage in communication behaviour export evaluation assess paired
    do
        python3 -m paired_long.expanded.launch "$stage" --cases 1 2 3 4 5 6 --workers 2 || exit 1
    done
    python3 -m paired_long.expanded.report replay

These commands never enable live model calls. The archive includes the native histories, post-processing inputs and judgments so that the later stages can also be inspected individually. To run just the report, set the three environment variables above and run the last command.
