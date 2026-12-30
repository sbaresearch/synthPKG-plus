# Cross-model behavioural refinement pilot

This is an exploratory follow-up on the [same six development histories](../behavioural-pilot/). Each of the three people has one rule-planned (S) and one prompted (P) history from January through March 2026. The baseline already includes structural and message refinement. Both behavioural refiners started from exactly that baseline. The profile, initial records, schedule and flexible appointments were verified against the archived inputs.

## What changed

[Per-history results](summary.csv) and [meeting-level differences](events.csv) retain the original identifiers. The previous GPT-5.4 mini results came from the constrained-choice run. GPT-6.3 Astra used the same prompts, low reasoning effort, permitted changes, verification rules and two-round limit. It raised ten concerns, proposed seven edits and retained three. One edit applied to four occurrences. These four meetings count as one behavioural decision.

| Refiner | Changed histories | Decisions | Changed meetings | Changed invitation senders | Changed visits | Behavioural flags before and after |
|---|---:|---:|---:|---:|---:|---:|
| GPT-5.4 mini | 3/6 | 5 | 6 | 5 | 1 | 12 to 12 |
| GPT-6.3 Astra | 2/6 | 3 | 6 | 6 | 0 | 12 to 12 |

For the German director, Astra reassigned a sales pipeline review from the client contact to the manager, and a regional team meeting from the client contact to a team member. The other meetings of both types involved internal contacts. For the Austrian student, four recurring supervisor meetings switched from a client contact to a manager who had also attended a thesis meeting. The graph provides no authoritative indication of the student's academic supervisor. All three P histories remained unchanged under Astra.

Both refiners preserved the two reference answers and their supporting links in every history. No new behavioural flags or SHACL violations arose. All 12 behavioural flags were in the student histories. Eight came from a title-based weekly schedule check with known limitations, three from meetings during trips and one from a weekend trip check. In the P history Astra recognised the three overlaps. It rejected a proposed shift to 13:00 because the trip ended at 12:30 and reaching campus could not be established. The two repeated seminars could not be rescheduled individually under this protocol.

## How to read the judgments

Claude Opus 5.6 received the profile and activity chronology without planner, model, original/revised or acceptance labels. Both orders had to favour the same version. The direct comparisons used exactly the same criterion. Byte-identical requests shared cached responses. Identical histories count as unchanged. Claude rated all six identical history controls equal.

- Against the baseline, Claude preferred both histories changed by Astra and all three changed by mini in both orders. It preferred all three Astra edits and four of the five mini edits when individual activity groups were shown beside their context. The timing of the clinical discussion received a tie and a preference for the revision.
- Directly comparing the two outputs, Claude preferred Astra for the rule-planned student, mini for the prompted student and the rule-planned laboratory technician, and gave different verdicts across orders for the rule-planned director. Two histories were identical.
- The previous GPT-4.1 mini judge gave order-sensitive judgments for all three quarter histories revised by GPT-5.4 mini. The same records received more stable preferences from Claude. Neither model supplies human ground truth. These three previously examined people cannot establish model superiority or general improvements in realism.

In the tables, before and after refer to the unrefined and revised behavioural versions. In the vs_mini column only, before denotes GPT-5.4 mini and after denotes Astra. A group can span several rows of events.csv.

## Offline verification

With dependencies from `make-study/requirements.txt`, run `python make-study/replay_behavioural_cross.py runs/cross-replay` from the repository root with a new output directory. This uses the prior pilot evidence plus the 56 new saved responses to reproduce the graphs, changes and judgments, and checks 51 cross-model output files. No API credentials are required.

The [usage ledger](usage.json) records 17 Astra calls and 39 Claude calls. Using the listed standard rates for [GPT-6.3 Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra) and [Claude Opus 5.6](https://platform.claude.com/docs/en/models/opus-5-6/overview), estimated cost for this follow-up was USD 1.10 excluding the prior pilot. Astra refinement and checks took about 80 seconds excluding judging.
