# What survived generation and refinement?

This is a post hoc analysis of 12 matched personas and 24 histories from January through March 2026. S and P use rule-based and LLM-based scheduling respectively. Both use a language model to write text. The analysis changes no records or frozen scores. It uses no new model calls, planted errors or human ratings.

## Generation safeguards

The raw response files reconstruct every writer output. The first filter checked the record type and cleaned 32 messages and 20 titles. The subsequent safeguard changed 344 of 799 messages and restored 95 series titles. Of these 344 messages, 312 returned exactly to their scheduled draft and 32 included an appended start time. A message can have several triggers. The intervention counts do not measure error correction.

| Message field | Flags after writing | Flag to pass | Flag to unassessable | Pass to unassessable | Unassessable to pass |
|---|---:|---:|---:|---:|---:|
| Date | 22 | 3 | 19 | 43 | 27 |
| Start time | 16 | 2 | 14 | 7 | 66 |
| Participant | 7 | 0 | 7 | 37 | 30 |
| Total | 45 | 5 | 40 | 87 | 123 |

The 45 flags occurred in 25 messages across four histories. The five passes came from three French student messages in P. For example, an invitation for 2 February at 11:00 originally referred to 7 January at 10:00. In contrast, the fallback for six French sales invitations in S discarded a repeated incorrect date and contact, leaving only the meeting title. The graph still links to the meeting. A missing text cue need not imply missing RDF evidence. All 24 histories passed the study shapes and retained both reference answers and their evidence when materialised at each audited stage.

The frozen time parser accepts one distinct clock reading. Of 52 messages triggering the ambiguity filter, 46 had a date and two readings matching the meeting start and end. In 35 cases the fallback lost the explicit date and both times. The other 11 kept the date and start. Recognising these ranges across all messages changes the count of checkable correct starts from 192 to 238 before protection and leaves 253 afterwards. The apparent gain falls from 61 to 15. This narrow sensitivity analysis does not classify every possible time expression.

## Weekly scheduling

The original rule identifies a weekly series by matching a configured title within a meeting title, ignoring case. One meeting can have several valid weekday and hour combinations. We froze the matched slot set for each pre-writer meeting ID and rechecked the actual time. The frozen histories provide no authoritative series ID for every meeting. Shortened titles can therefore hide genuine series even before writing.

| Cohort | S outside slot | P outside slot |
|---|---:|---:|
| Published titles | 7/172 | 40/101 |
| Pre-writer membership | 7/172 | 31/80 |
| Pre-writer membership, six personas assessable in both | 7/123 | 31/80 |

Rewriting titles made 21 additional P meetings eligible. Nine were outside the slot, all for the same Austrian healthcare worker. In the six comparable pairs, the P rate was higher in four, lower in one and tied in one. These are descriptive estimates of schedule adherence.

## What the critic changed

The accompanying coding file assigns one primary interpretation to each retained edit using the scheduled topic, displayed calendar, date, place, participant and both messages. The coding is a retrospective assistant assessment. The automated judge outputs were visible. It is not a blinded human assessment and cannot independently validate the judge.

| Interpretation | S | P | Criterion |
|---|---:|---:|---|
| Clarification | 10 | 5 | Adds or disambiguates a supported detail |
| Correction | 0 | 2 | Replaces an explicit online claim with the recorded physical venue |
| Topic alignment | 0 | 1 | Replaces review with team sync, where the original could be generic |
| Wording | 0 | 3 | Rephrases a topic or reformats an already explicit date |
| Less specific | 3 | 0 | Drops a supported descriptor but leaves a recognisable topic |
| Lost topic | 2 | 0 | Copies a slash over a meaningful topic |
| Mixed | 0 | 1 | Adds a contact while removing a frequency claim of uncertain validity |

The paired judge classified the two venue edits and the topic alignment as repairs. A supplementary scan for remote terms in messages linked to physical meetings found eight matches after writing. Six lost the remote cue without stating the venue during protection. Both remaining invitations explicitly named the client venue after refinement. This scan is deliberately narrow. The original attendance rule covers online meetings only.

For the text-only ablation, five of seven new conflicts followed an assumption that repeated messages must describe identical venues or topics. In the other two, the critic claimed knowledge of a title or place absent from its input. The calendar-only condition copied two unusable titles. The condition also supplied with the scheduled topic avoided both. Separate conditions reuse the same underlying messages and must not be pooled.

## Reproduction

Run from the repository root with the study dependencies. Use fresh output directories. If a checked replay already exists, only the second command is needed.

~~~sh
python make-study/replay_confirmation.py runs/confirmation-replay
python make-study/confirmation_diagnostics.py runs/confirmation-replay runs/diagnostics
python -m pytest -q make-study
~~~

The scripts validate archived writer responses, message IDs, unchanged structured fields, the frozen score ledgers, all coded message pairs and their accepted-round critic explanations. The diagnostics were checked on the original histories and a separate offline reconstruction from the response archive.

The main outputs are summary.json, revision-audit.csv and revision-histories.csv. The other tables provide the per-stage text, rule outcomes, changes in assessability, evidence checks, date and time ranges, venue cues and weekly membership. In these files, schedule is the reconciled draft, raw is the unfiltered writer output, typed is the first filter, initial is the protected graph, model is the revision before the final veto, and revised is the retained version. The deterministic correction stage changed no records. matched.csv uses only personas with a recognised weekly series under both planners.
