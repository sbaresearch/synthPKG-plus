# Monthly invitation filtering and refinement evidence

This is an exploratory re-evaluation of the same 18 main and six replication personas. Every persona has an S history planned with rules and a P history planned with an LLM. All 48 histories cover January to March 2026. A replication history with the same profile name as a main history belongs to a different person. The two reruns reuse these personas and do not constitute further independent replications.

## Reproduction

The scripts are based on revision 4eae1d87a01b3e1aeb30dddf43c241c5297cfedc with the changes included in this package. In a Python 3.14 environment with make-study/requirements.txt installed, run the following from the root of the supplied package. Choose a new output directory.

~~~sh
python make-study/replay_boundary.py runs/recheck
~~~

This command needs no API key or network access. It replays the original comparison, checks its 52 reference files, reconstructs the corrected histories and RDF, runs the standard checks, replays both ablations and audits, then compares the thirteen CSV files in report/ byte for byte. The two compressed response archives include reusable calls. Their file counts do not measure API usage. No human scores are included.

## What changed

Previously the month of an invitation's sending time had to match the requested meeting month. The corrected filter also admits a notice sent in an earlier month within the study window if its linked meeting falls in the requested month and the participant matches. All usual format, identifier and date checks still apply.

* The filter run uses the original meeting proposals and old prompts. Only the newly admitted messages require new writing. The standard critic runs again on affected batches. All original records before refinement were checked for equality. The newly admitted 47 invitations in 22 histories cover 44 additional meetings in 21 histories.
* The linked run also corrects the instructions sent to the model. Exact matching requests reuse their responses. Changed requests run through the rest of the pipeline. The proposed meetings and all S records stay fixed. Reconciliation of new dependent records changes the times of 14 meetings in six P histories. The linked run evaluates the corrected system. Only the filter run isolates the effect of admission.
* The same 22-message response limit applies to P as in the original comparison. Across four months in two P histories, this alone makes complete invitation coverage impossible for at least ten meetings. The S generator derives its invitations and visits directly from meetings. Differences here measure system behaviour, including these design choices.

## How to read the files

Start with report/per-history.csv for a side-by-side comparison. Use report/linked-histories.csv for the full rerun, report/filter-histories.csv for the isolated change and report/message-changes.csv for the exact text. Keep the keys cohort, history and condition together. A record identifier alone need not be unique across histories. Original and regenerated identifiers can denote different invitations. Sample changes in message text should be compared only within a run.

The coverage files describe initial records. The histories files compare the messages after rule-based correction with those after text refinement. The archived results are repeated as a reference in the two sets of files. Do not count those twice. The summaries separate the two cohorts and planners. The omit-one-history files show sensitivity to influential histories. The report includes all histories with no changes.

* Standard uses the complete review procedure, including message, purchase and reservation records. Only messages can be edited. The common checks run before and after revision.
* A, B and C use identical message batches, instructions, opaque identifiers, model and safeguards. A exposes only the text to the model. B adds the linked calendar details. C also supplies the meeting topic from the schedule before the title was written. It is an internal source, not a fact independently observed about a person. All three retain identical deterministic safeguards that may inspect structured fields. The standard procedure uses a different prompt and mixed batches, so it cannot serve as arm B.
* GPT-5.4 mini (2026-03-17) performs critique, revision and verification in separate calls, with at most two rounds. GPT-4.1 mini (2025-04-14) compares each distinct edit to its original in both orders with all appointment details and the planned topic. The reviewer sees no arm labels. Identical inputs share judgments. Each run also includes one unchanged pair per history. All 48 controls in each run yielded ties. A shared pair across runs is not independent evidence.
* A repair requires a change from contradiction to no contradiction, supported in both orders. A new contradiction is the reverse. Disagreements are recorded separately. Preference is a separate judgment of usefulness. A history is positive if more edits favour the revision than favour the original. Even includes histories without changes. The model judgments are exploratory and sometimes wrong.
* The screen columns are a separate single-version assessment of every invitation. Original and revised variants of an invitation never appear together in one screen batch. Reused versions within a run have the same label. The screen also sees the planned topic. Its labels can differ from paired judgments and should not be pooled with them.
* The rules columns count changes in the original automated checks. Lost and gained refer to whether the check could be applied. An edit that deletes a checkable time may remove an opportunity to verify it. This differs from losing the graph links behind an answer. The weekday diagnostic uses a single explicit English weekday or abbreviation and the appointment date. It is an additional audit, outside the original rules.
* Contrasts use net preference or net repairs per 100 messages within a history, then average the two planners for each persona. Percentile intervals resample paired personas 10,000 times within each cohort. They describe this small exploratory sample. They do not measure variation across different LLM runs, new locales or human evaluators.

## Main findings

| P measure | Original | Filter only | Full corrected run |
|---|---:|---:|---:|
| Main meetings with messages | 352/441 | 388/441 | 396/441 |
| Replication meetings with messages | 107/181 | 115/181 | 157/181 |
| Main meetings with matching visits | 249/273 | 249/273 | 273/273 |
| Replication meetings with matching visits | 110/134 | 110/134 | 108/134 |

All 26 missing visits in the last column come from an empty March visit response for the replication healthcare worker in France. The 985 shared S meetings all have messages and the 673 in-person S meetings all have matching visits. Both planners retain the two fixed answers in every history.

| Full run | Edits | Revision preferred | Original preferred | Repairs | New contradictions | Histories favouring revision / original / even |
|---|---:|---:|---:|---:|---:|---:|
| Standard | 96 | 47 | 33 | 22 | 0 | 11 / 6 / 31 |
| A | 21 | 2 | 18 | 0 | 13 | 0 / 5 / 43 |
| B | 34 | 25 | 4 | 22 | 0 | 6 / 2 / 40 |
| C | 32 | 27 | 3 | 23 | 1 | 7 / 2 / 39 |

The counts above are paired model judgments. The calendar provided the clearest benefit. The added topic did not consistently improve the calendar condition. Relative to A, B improved the mean net preference by 1.60 per 100 messages (exploratory 95% interval 0.43 to 2.91). C relative to B gave 0.18 (−0.61 to 0.94). The single-version screen flagged 155 of 1540 messages before editing and 167, 131 and 136 after A, B and C respectively. With the filter change alone, the screen flagged 140 of 1519 before editing and 153, 121 and 120 after A, B and C.

In the full run 20 of the 22 B repairs come from one rule-planned French healthcare worker. Both B and C correct 17 references to a project review in 66 ward-round invitations and three online attendance errors for office meetings. In the full run, C changed two Monday standups to Tuesday although the meeting dates were Monday 9 and 16 February. The paired judge detected one. Standard introduced one of these errors. No original automated rule changed from fail to pass during message refinement. The evidence supports a narrow finding about repairing specific text conflicts. It does not show general gains in behavioural realism.

### Which details did the model preserve?

The post hoc platform audit in platform-cues.csv considers online appointments with exactly one named service in the scheduled topic. It recognises Zoom, Webex, Google Meet and Teams. In the full run 288 invitations qualify, all from S. Of the 185 invitations that originally named the correct service, standard refinement removed it in 30 cases. A replaced it with a different service in 11 cases. B removed it in five cases and C in one. This measures whether a specific useful detail survives revision. It cannot establish comparative performance on P or overall realism.

The corrected runs used the original cohorts previously inspected during development. For an independent confirmation, keep the same measures and freeze the prompt, batch size, coverage policy, guard rules and history-level analysis before collecting additional histories. Current reviewer forms refer to the original comparison and should be aligned with the selected run before use.
