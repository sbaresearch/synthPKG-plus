# Offline human review

This directory builds the two reviewer forms, the two-session interface and the private scoring key. It uses the study outputs gathered for the paper. Build only on the coordinator's machine. No network access or model calls are required.

The twelve frozen human reference answers are kept in the private v7 coordinator archive (the v6 reference key is also compatible). Set `SYNTHPKG_REVIEW_KEY` to the extracted `key.json` before rebuilding the forms. The automated experiments and the public excerpt check (`python experiments/make/human_review/pkg100_cases.py` with the import paths below) require no private files.

From the project root, use the same Python environment as for the longitudinal experiment. The first two arguments give the output directory and the six-history archive. An optional third argument selects the confirmation run or offline replay directory (default runs/confirm12).

```sh
export PYTHONPATH="$PWD:$PWD/experiments/make"
python experiments/make/human_review/build.py runs/human-v7/release /path/to/Six-histories.zip runs/confirmation-replay
python experiments/make/human_review/verify.py runs/human-v7/release
```

The verifier uses Node.js 18 or newer to check rendering, completion, backup, resumption and final export. Tests use in-memory fixtures only. Scoring completed reviews uses only the Python standard library. See COORDINATOR.md.

## Inputs

- The PKG-100 release in experiments/make/results/pkg-100-social supplies the observed records. The builder checks the archive digest. Keep the coordinator key and mapping separate from the reviewer packages.
- runs/external contains coordinator-key.csv and Rater-A.html from the external experiment.
- The confirmation run contains 24 *_01 history directories in confirmation/, each with profile.json and initial/records.json.
- The same run’s audit/cases.json supplies the standard revisions and unchanged controls. We exclude ablation-only revisions and verify message text against the graphs’ record files.
- Six-histories.zip contains design.json and history.nq under long01 to long06. The script checks the file digests and observed triple counts, then projects visible records and the specified circumstances. It does not expose the private or annotation graphs. With no second argument, a build reuses an existing local extraction under runs/human-v7/long. Supply the archive again whenever the original data change.

The released forms use the same observations and fixed sample for both researchers, with different orders and opposite presentation of message and activity alternatives. The HTML file is self-contained and asks for no login. Local browser storage is best effort. Use Save a copy before closing. The reviewer materials are intended for internal research use. Keep the keys, source data, logs and returns private.

## Sampling and assignment

- Select six persona pairs uniformly from subsets with two pairs per country and one per template using seed 72601. Draw active date windows with seed 4377. On the same three dates, both planners must generate at least two meetings, purchases or trips including a meeting. The two fixed commitments do not count towards eligibility. Separate matched excerpts by six places. Sampling uses no quality scores or human judgments.
- Retain all six full longitudinal histories, twelve transitions and six stable dates. The stable date is sampled uniformly for each history with seed 23600 plus its numeric source index. Dates must have 28 days of observation on either side including the pivot as the first day of the second interval, with the pivot at least 56 days from both transitions. A recurring contact appears as an attendee or thread sender in at least two records in that interval.
- Present all twelve external calendar excerpts. No communications or automated flags are assigned for human verification.
- Give both researchers the same twelve short excerpts, one per competency question. Each presents 2–5 records for one person or a pair. The fixed examples exercise specific distinctions, including whether the records suffice for an answer. They are purposively selected. The two forms use different question orders. Each requires one of four answers and a selection of evidence. No free-text explanation is required for these twelve cases.
- Draw one revision uniformly per edited confirmation history in sorted history order and then five distinct identical pairs from the control pool with seed 75312. There are 13 such histories. Each researcher sees six revisions on one side and seven on the other, in opposite positions across forms. Human assessments use a new package ID to prevent resuming a development form.

- Sample one accepted activity group per changed history per refiner. Give timing changes priority where present, otherwise draw from all accepted groups (seed 47913, sorted history identifiers, mini followed by Astra). Show identical changes from both models once. Use one identical meeting from an unchanged history per planner as a control. No model preference or test label is used for selection. The two forms show opposite sides and independently shuffled orders. Source data come from the frozen behavioural archive. Both forms use the same unaffected context from the baseline history, with other meetings, trips and absences available on demand.

The scoring script reports jointly assessable ordinal agreement, per-history ratings, individual CQ results and decoded message and activity preferences. See COORDINATOR.md for reporting guidance.
