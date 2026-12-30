# Separating generation, safeguards and LLM refinement

Protocol 4 is a development pilot. It uses the same Hamburg frequent-traveller profile for January 2026 as [protocol 3](VALIDATION.md). S uses rule-based planning. P uses prompted planning. Both use local Qwen3 14B for writing and critique. The comparison verifies that the profile and every initial proposal agree with the previous run. Identical model requests reuse recorded responses. The changed P writing request and the contextual reviews ran locally. No annual data or human judgments enter the estimates.

## What changes during generation

1. **Check the draft schedule.** For a configured weekly series, group matching titles, partners, places and durations by week. Prefer the configured slot. Exclude surplus proposals and their dependent notices before graph construction, retaining the proposal log. Keep fixed commitments. A distinct partner or linked payment prevents automatic consolidation. For a flexible meeting that conflicts with an absence or another appointment, look for an available time on that day or the next. Move unambiguous notices and the visit together. Never move a purchase. A payment must already fit the proposed time. Log abstentions.
2. **Reconcile travel.** Nested trip proposals at the destination of a fixed journey are treated as itinerary components. Their descriptions remain in the log. They are no longer separate trips in the observed graph. A booking at or after departure may take the time of the earliest linked advance transport payment. This is a generation assumption, not historical evidence of a purchase or booking time.
3. **Check what the writer changed.** Compare the writer's wording with the draft and the linked event. Reject changes to structured fields. Restore the draft when the writer changes a verified date, time or message type. If the meeting date is explicit but the time is absent, append the scheduled start time. Preserve configured series titles. The check is conservative and does not establish that the text sounds natural.

## What the reviewer can change

After the existing deterministic repairs, SPARQL retrieves records grouped by activity. The critic sees the title, place, date, time and named counterpart next to the relevant messages, bookings and purchases. The model reviews these groups in small batches. It must quote a conflicting passage and identify the activity. A separate request proposes a replacement message. A further request to the same model reassesses the original and revised text. This last judgment is not independent human validation. The loop stops after a round with no accepted change or two rounds. The previous reviewer allowed three rounds.

A revision can change message text only. Structured data, payments and bookings remain fixed. Other concerns are reported for review. Checks cover references, existing benchmark evidence, protected graphs, SHACL findings and changes to explicit dates, times and participants. See the [S log](results/pilot-v4/DE-frequent_traveler_S_01/decisions.json) and [P log](results/pilot-v4/DE-frequent_traveler_P_01/decisions.json).

## Pilot observations

| Final graph | S previous | S updated | P previous | P updated |
|---|---:|---:|---:|---:|
| Observed records | 33 | 33 | 45 | 28 |
| Calendar entries | 10 | 10 | 13 | 8 |
| Meetings with linked notices | 10 | 10 | 11 | 6 |
| Correct dates on all meeting notices | 10/10 | 10/10 | 17/22 | 12/12 |
| Correct dates on retained notice IDs | 10/10 | 10/10 | 10/12 | 12/12 |
| Correct start times stated | 10/10 | 10/10 | 0/22 | 12/12 |
| Weekly reviews in their specified slot | 3/3 | 3/3 | 4/9 | 4/4 |
| Physical meetings during illness | 0/6 | 0/6 | 1/2 | 0/2 |
| Bookings strictly before departure | 1/1 | 1/1 | 0/1 | 1/1 |
| Supported anchor questions | 2/2 | 2/2 | 2/2 | 2/2 |
| SHACL findings | 0 | 0 | 0 | 0 |

See [stage counts](results/pilot-v4/stages.csv) and [individual notices](results/pilot-v4/message-trace.csv). The old P writer changed nine correct dates. The previous reviewer recovered four. Applying only the new safeguard to that same old writer output produced 22 correct dates and supplied all 22 missing times. The safeguard row for version 3 is a separate diagnostic and never feeds the previous critic.

The new P schedule has five fewer weekly proposals, ten fewer notices and two fewer trip records. The same four Monday occurrences remain. Two intersecting trip pairs become one itinerary with no pair to assess. A café meeting, visit and two notices shifted from 15 to 16 January. The 8.50 café purchase already occurred on the 16th. The linked booking uses the first of two advance transport payment times as a draft assumption. See the [schedule log](results/pilot-v4/DE-frequent_traveler_P_01/schedule-log.json).

The S writer supplied correct dates and times for ten undated notices. In P, the new writer retained all twelve dates, supplied no start times and turned six invitations into reminders. The [writer safeguard](results/pilot-v4/DE-frequent_traveler_P_01/writer-log.json) restored the invitation type and supplied the times. Neither history received an accepted edit from the new critic. It flagged an apparently unrelated grocery purchase linked to an online sales meeting. The link remains unresolved. The new P calendar still lacks the monthly business review, one café meeting has no notice, and ten online meeting notices do not explicitly establish the attendance mode. Observed consistency therefore does not imply complete or plausible histories.

The old S and P reviews together used ten requests. The new reviews used three. These counts reflect different review scopes, input sizes and numbers of proposed edits. Do not extrapolate wall times from cached generation or infer general cost savings.

## Validation design

The [regression set](results/validation-v4/regression/summary.csv) repeats the original Graz and Nantes cases. The [fresh set](results/validation-v4/fresh/summary.csv) uses separate Salzburg and Nice histories with a new seed, months, names, item order, dates and wording. Both sets use the same six error categories and automatic scoring predicates. Each set contains two histories with six faults and six valid controls apiece. Both critics receive the very same deterministically repaired records within each pair. The case labels are used only for scoring. The fresh fixtures use the same design and team as the original test. They are independent of the pilot histories, with no external human judgments.

Compare each final graph to the rules-only stage to measure the incremental contribution of the critic. Check the [case ledger](results/pilot-v4/llm-attribution.csv) and [intermediate edits](results/pilot-v4/edit-log.csv) for regressions and changes to controls. A different wording on a control need not mean factual damage. The automated test can miss an incorrect intermediate edit and reject a valid paraphrase. The [identical-input comparison](results/pilot-v4/same-input/summary.csv) is an exploratory diagnostic on the previous unguarded pilot. It is separate from the independent cases.

## Results of the paired tests

| Test | Rules only | Previous pipeline | Updated pipeline | Valid controls edited, previous → updated |
|---|---:|---:|---:|---:|
| Regression, 12 faults and 12 controls | 8 | 9 | 9 | 0 → 1 |
| Fresh, 12 faults and 12 controls | 6 | 6 | 10 | 4 → 0 |

Neither pipeline failed a final automated check on a valid control. The fresh set used seed 27390744. Rules repaired two participant links, two visit links and two scheduling conflicts with dependent records. The updated model corrected both incorrect names, one of two dates in words and one of two compulsory attendance instructions. It missed a notice stating 5 September for a meeting on 7 September and a virtual meeting requiring attendance in the laboratory. One name was initially changed to another incorrect person and recovered in the second round. The regression set also contained an unnecessary campus-to-online edit reversed in the following round. The final message on that valid control was rephrased.

These are scores under the unchanged predicates. The attendance predicate rejects some legitimate paraphrases. It rejected the previous model’s “required in the online meeting” on the fresh set and the updated model’s “must report online” on the regression set. In each case the physical requirement was removed. These examples warrant independent assessment. Do not equate the four-point difference in the fresh repair count with four additional semantic successes over the previous model.

### Identical messages and the date-format check

On the previous P input, 13 of 22 notices had correct dates. The previous reviewer corrected four of nine wrong dates. The updated reviewer supplied all nine correct dates. Its original final safeguard vetoed five equivalent dates written in words. We discovered this in the pilot and added recognition of complete English dates alongside ISO dates. Replaying the same model responses then retained all nine changes. The [comparison](results/pilot-v4/same-input/summary.csv) separates both guards and the [text changes](results/pilot-v4/same-input/changes.csv) show one remaining topic mismatch. This is a post hoc diagnostic. Replaying the updated guard on all four validation histories confirmed identical final records and decisions. The original methods and input digests accompany each validation set. Subsequent changes to date parsing and reporting are documented here.

The available evidence supports targeted correction of some contradictions. It cannot establish that the generated histories are more realistic overall. The schedule now consolidates overlapping trip components, so trip overlap is also excluded as an independent realism measure for protocol 4.

## Reproduction

Run these commands from the repository root with the study dependencies installed. The replay uses recorded model completions and checks the regenerated scores, decisions, case records and comparisons. The two blinded HTML forms are generated locally. Keep the coordinator key private.

~~~sh
python make-study/study.py replay-v4 runs/check-v4
python -m pytest -q make-study
~~~

For a new local pilot and validation, use clean output directories and a local Ollama server serving qwen3:14b. A new validation directory generates a different fresh sample. The original cases and earlier responses remain fixed.

~~~sh
python make-study/study.py matched runs/pilot-repeat --months 1 --runs 1 --profile DE-frequent_traveler
python make-study/study.py validation-v4 runs/check-new-cases
~~~
