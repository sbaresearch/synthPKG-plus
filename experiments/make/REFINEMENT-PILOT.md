# Generation and refinement pilot (version 2)

This is the historical comparison. The current `matched` command uses [version 3](VALIDATION.md). Use the offline commands below to reproduce version 2.

The development comparison uses one January 2026 profile in Hamburg and one run per planner. S uses the rule scheduler and P uses prompted planning. Both receive the same input profile and commitments and use Qwen3 14B locally for writing and review. P receives no S records. P here denotes the planner and has no connection to P-ContextBench.

## Results

The [error study](results/known-errors/summary.json) compares corrections to the same ten faults. The original loop repaired none. Deterministic repair restored two visit links and resolved two scheduling clashes. The editor corrected both wrong dates, one of two incorrect names and one of two attendance instructions. It also introduced a wrong date in a valid invitation. The final safeguard blocked that edit. One valid invitation was reworded without changing its meaning. Five of the ten controls attracted at least one concern.

The automated checks recognised all ten injected faults and flagged none of the controls in the calibration set. On a separate wording probe, they could assess only three of six faulty messages and three of six valid ones. All six that could be assessed were classified correctly.

| Generated history | S original | S updated | P original | P updated |
|---|---:|---:|---:|---:|
| SHACL findings | 0 | 0 | 2 | 0 |
| In-person meetings linked to matching visits | 5/5 | 6/6 | 0/2 | 2/2 |
| Overlapping meeting pairs | 0 | 0 | 1 | 0 |
| Meetings identifying a counterpart | 8/9 | 9/10 | 1/5 | 1/13 |
| Linked messages with assessable participant agreement | 8/8 | 9/9 | 1/3 | 2/10 |

No revision was accepted on either updated history. The critic reported no issue in S. Its sole concern in P treated a remote meeting as an in-person event and cited an unrelated visit. The observed improvements occurred during generation and graph construction. The P planner produced six visits for two activities. Four exact copies with different identifiers were excluded, along with three meeting proposals reusing identifiers from previous stages. The raw responses and exclusion logs are retained. The reservation in P was made at departure and one café meeting fell during an illness interval. These schedule and linkage issues fall outside the editor's text permissions.

## Reproduce the results offline

Use the environment in [the project handoff](../MAKE-HANDOFF.md). Choose new output folders. These commands require no API key or running model.

```sh
python -m pytest -q make-study/test_journal.py make-study/test_refinement_v2.py
python make-study/study.py compare-pilots runs/pilot-review
python make-study/study.py replay-errors runs/error-review
python make-study/study.py rule-audit runs/rule-review
python make-study/study.py review runs/pilot-review/current
```

The first replay rebuilds both pilots from their recorded model responses. It checks the measurements and decisions, verifies common profile fields and scores both versions with the same diagnostics. The second regenerates the labelled cases and verifies the entire scoring output. The rule audit replays 20 annual S schedules, with identical seeds in each version. The review command prepares blinded materials for two researchers. Keep the key separate from the rating forms.

## Interpret the comparisons

* **Generation.** Compare the initial versions in [pilot-comparison.csv](results/pilot-v2/pilot-comparison.csv). Scheduling, venue selection, model instructions and text handling changed together. The same profile can produce different records. Neither a larger calendar nor greater variation establishes that a history is realistic.
* **Repair on identical input.** [The fixed-input replay](results/pilot-v2/fixed-input-repair.json) applies the new deterministic step to the original schedules without regeneration. A missing visit link requires a unique match in both directions on time and site. A meeting can move only when it is online, has an explicit scheduling window, has no dependent invitation and the new interval is free. Only the error cases specify such windows.
* **Refinement.** Compare initial, structural and revised rows within each updated history. SPARQL groups records by activity. Each request includes neighbouring records, relevant profile facts and summaries. The critic identifies conflicting records. The graph resolves which record refers to the other. The editor may revise the dependent text. An unchanged message can trigger one request to replace a quoted phrase. The system checks each proposed change for new SHACL findings, missing evidence and protected facts. A further model call assesses the proposed edits together and returns separate verdicts. The loop ends after a round without changes or three rounds. Acceptance is a model decision. Only evaluation against separate evidence establishes a repair.
* **Known errors.** Two histories each contain five errors and five matched controls. The answer key stays outside the prompts. [Cases](results/known-errors/cases.csv) report final outcomes by record. A flagged case means the critic cited its record or event, or the structural step flagged it. A correct diagnosis requires more than citing the right record. The original, deterministic and complete procedures start from the same cases. A change to a valid control and damage to it are reported separately.
* **Detection.** [Calibration](results/known-errors/check-calibration.csv) tests the evaluation rules separately. [Alternate wording](results/known-errors/alternate-wording.csv) changes how the six text errors and six text controls are expressed. This second check does not send new prompts to the model. Both are development tests. The checks and retry logic were developed while inspecting these examples.

## Denominators and limits

The model approved a wrong date during development. A subsequent publication check compares explicit dates, clock times and the names of known contacts with the linked meeting. It reverts an unsupported invitation edit in full. The model outputs and the results after this check are preserved separately as `hybrid` and `guarded` in the error study and `model` and `revised` in the planner comparison. These checks cover a limited set of expressions. They do not prove that the wording makes sense.

An overlap involves two meeting intervals, including remote meetings and intervals crossing midnight. The summary distinguishes affected meetings from distinct pairs. A visit must match the linked meeting in time and place. Travel is assessed on consecutive same-day physical activities at distinct sites. A scheduled online call interrupts available travel time. Travel bounds are scenario assumptions. A trip overlapping another trip may be a component of the same journey, so the pair is a review flag. Likewise a weekly meeting off its usual slot can be a legitimate exception.

Per-rule denominators include passes and flags. Missing evidence and exceptions are separate. Lost opportunities never count as repairs. The planner conditions on illness records, which are excluded from the observed graph. Participant agreement is checked only where both the invitation and meeting identify the counterpart. No average across these checks is a validated realism measure. The pilot cannot support a population comparison or replace human ratings.

For a fresh run of the original calibration cases use `python make-study/study.py known-errors runs/fresh-errors` with the local engine. The recorded responses enable exact reproduction even when a fresh sample differs. Model duration includes local queueing and development runs were interleaved. Do not use the duration column to compare planner speed.
