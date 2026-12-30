# Participant selection and coordinated repair

## What changed

The pilot repeats the January 2026 Hamburg profile used in the preceding [development run](REFINEMENT-PILOT.md). It uses the same fixed commitments, initial settings and local Qwen3 14B model. S regenerates the rule-based schedule. P reuses identical cached requests through the calendar proposal. A separate model request selects missing participants from the profile before the generation of messages. Subsequent requests use the updated data. Both methods treat explicit solo tasks separately and reuse a counterpart across repeated instances of the same series. The role and solo classifications are heuristic. A contact link alone provides no evidence that the social choice was realistic.

The common repair procedure uses corroborating evidence to recover participant links and requires a unique time and site match for a visit. For generated one-off appointments, a study assumption allows changes from 09:00 on the scheduled day to 18:00 on the next day. Candidate starts use half-hour steps. The procedure checks working days, absences, travel, venue hours and prior commitments. It changes the meeting, visit and explicit invitation dates together, preserving the original sending times. A linked purchase, a fixed record or ambiguous wording can prevent a move. The method also reconciles unambiguous date or name references in single-counterpart invitations. These are deterministic operations. The language model reviews the resulting records and proposes text edits. The final check can veto unsupported text changes.

## How to read the comparison

Use the [pilot table](results/pilot-v3/before-after.csv) to compare the previous and updated generators at the same stage. The initial, structural, model and revised rows separate generation from deterministic repair, model decisions and the final safeguard. An extra row applies only the new structural repair to each previous input. The [decision log](results/pilot-v3/fixed-input-repair.json) gives the reasons for any changes or abstentions. Meeting-linked messages include reminders. Count distinct events as well as messages. A reminder before the first recorded invitation is a review signal because the history may omit prior communication.

The [validation summary](results/validation-v3/summary.csv) and [individual cases](results/validation-v3/paired-cases.csv) compare both methods on the same two fresh synthetic histories. These contain 12 faults and 12 valid controls across six categories. Each history has one fault and one control per category. Both versions use the same model seed per history and a maximum of three rounds. The case generator and scoring predicates were fixed before model review. The refiner receives the records and profile only. Scoring uses separate expected facts and conservative wording checks. A successful edit must retain the details required by the corresponding case. Report damaged controls separately from controls whose wording changed. No result from the earlier calibration set enters these denominators.

This is a held-out test designed by the same team. Two histories cannot establish a population effect. Two researchers completed the human assessment; the paper reports the results, and the answer key and individual responses are not part of the repository.

## January pilot results

| Measure after refinement | S previous | S updated | P previous | P updated |
|---|---:|---:|---:|---:|
| Shared activities identifying the counterpart | 9/10 | 10/10 | 1/12 | 12/12 |
| Messages with matching structured sender and participant | 9/9 | 10/10 | 2/10 | 22/22 |
| Messages with correct meeting dates | 9/9 | 10/10 | 10/10 | 17/22 |
| Messages with assessable times | 9/9 | 10/10 | 10/10 | 0/22 |
| SHACL findings | 0 | 0 | 0 | 0 |
| Supported benchmark questions | 2/2 | 2/2 | 2/2 | 2/2 |

Both P calendars contain 13 entries. One is a solo preparation block, excluded from the shared-activity denominator in both conditions. Of the original ten P messages, eight had no linked participant against whom to verify the sender. The 22 new messages refer to 11 distinct shared activities. Participant agreement is partly enforced by construction and does not measure plausibility.

The P writer changed nine correct dates in the drafts. The model corrected four during refinement. One corrected notice still called the weekly sales pipeline review a project review. S had no accepted revisions. Neither history lost reference evidence. P still has a reservation at departure, five weekly reviews outside the scheduled slot and a café meeting during illness. The associated purchase prevented automatic rescheduling. The separate [writer check](results/pilot-v3/writer-sensitivity.csv) retained all 22 original dates by reverting ten messages, including a change of message type. It cannot supply missing meeting times.

## Held-out results

The previous method repaired 2 of 12 injected faults on the new inputs. The updated method repaired 9. Neither version changed a valid control. The comparison uses the same inputs in both conditions. The 8 of 10 repairs reported for the earlier development examples come from a different test set.

| Fault | Previous | Updated |
|---|---:|---:|
| Missing or incorrect participant link | 0/2 | 2/2 |
| Missing or incorrect visit link | 1/2 | 2/2 |
| Conflicting schedule with linked records | 0/2 | 2/2 |
| Incorrect name in an invitation | 0/2 | 1/2 |
| Incorrect date in an invitation | 0/2 | 1/2 |
| Conflicting attendance instructions | 1/2 | 1/2 |

The updated deterministic step repaired eight faults. The text model added one attendance correction, the same one it made with the previous method. The Graz history ended with six of six errors corrected. The Nantes history retained one incorrect name, one incorrect date and a request for physical attendance at an online session. Wording and profile varied together, so the difference cannot be attributed to location or occupation.

## Separate writer check

The pilot exposed dates that changed when a language model rewrote a message. The exploratory writer check reverts to the original draft if a date or time that agreed with the calendar disappears or changes, or an explicit invitation becomes a reminder or vice versa. The replay writes `writer-sensitivity.csv` and `writer-reversions.csv` alongside the primary comparison. The check was added after examining the pilot. It is excluded from both the main pilot outcomes and the held-out comparison.

## Reproduce locally

Use the environment in the [handoff](../MAKE-HANDOFF.md). Choose a fresh output directory. The following commands do not call a model service.

```sh
python -m pytest -q make-study/test_journal.py make-study/test_refinement_v2.py make-study/test_coordinated.py
python make-study/study.py replay-v3 runs/check-v3
```

Give each reviewer only their respective HTML form in `runs/check-v3/review`. Keep the coordinator key private. Each form contains the validation records and two calendar windows around the pilot commitments. Identical presentations are rated once. The two versions have independent orderings and display codes. Each researcher records consistency, plausibility and a brief justification, then saves a JSON file. Score the two returned files with the matching key.

```sh
python make-study/study.py score-review runs/check-v3/review --reviewers returned/review-A.json returned/review-B.json
```

For new local model calls, the following commands restrict the planner run to the single development profile. The validation command draws fresh concrete cases from the same templates. Fresh responses may differ even at the same seed.

```sh
python make-study/study.py matched runs/new-pilot --months 1 --runs 1 --profile DE-frequent_traveler
python make-study/study.py validation runs/new-validation
```
