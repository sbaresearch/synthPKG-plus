# Matched comparison and four-year tests

These are outputs of the paper's experiments. S and P denote rule-based and LLM planning. P-ContextBench is a different dataset. The paired S/P experiment uses the common calendar, travel, visit, message and purchase projection. Its scores cannot be read as a test of every domain or all twelve competency questions.

## Reproduce the results offline

From the repository root, install the packages from experiments/make/requirements.txt in a Python 3.14 environment. Run the following in a fresh output directory.

~~~sh
python experiments/make/replay_comparison.py runs/matched-replay
~~~

The script uses saved model responses, regenerates the JSON records and RDF datasets, recalculates all intermediate and final scores, reruns the error controls, message audit, title sensitivity check and four-year test, then compares them to the published files. No API credentials, network or local LLM are needed for replay. To run only the four-year tests use the following command.

~~~sh
PYTHONPATH=synthpkg python experiments/make/life_changes.py runs/life-changes
~~~

## How to read the evidence

- The main experiment crosses six templates with three countries. The separate replication uses one new profile per template with different persona and scheduling seeds. See each protocol.json for inputs. The first run used January through March 2026. The replication kept that period and the same method. Both include the same two anchor events. Their answerability can establish retention of the specified evidence but says little about unprompted coverage.
- Each scores directory contains stages, reviews, edits, timelines of rule outcomes, response counts and processing times. Use transitions-by-arm.csv. The formal row compares initial records with deterministic corrections. The critic_final row measures only subsequent changes in message text. The end_to_end row includes both. Lost and gained refer to whether a check can be applied. Losing a cue for the attendance rule does not necessarily mean a reader loses the same information. Meeting overlaps count affected meetings, so one conflicting pair can contribute two flags.
- Counts in costs.csv refer to stage and request together. A repeated request in a later round is a new response. A cached replay of the same request within a stage is counted once. Model times measure the original HTTP request durations. They do not measure end-to-end wall time in a concurrent run.
- In the two audit directories, cases.json links each decision to its evidence. Verdicts are blinded GPT-4.1 mini judgments made twice, once in each order. Only rows with edited equal to 1 belong to the preference comparison. Identical-text controls should be ties. The audit was added after examining the first outputs. These are model judgments. Human review is pending. The weekday and topic files provide additional descriptive checks outside the original rule set.
- Controls use frozen artificial contradictions and matched valid examples from validation-v4/fresh. A corrected date that loses the request to read the agenda still fails. Responses in controls and title-rerun are separate from the primary histories. The title sensitivity test reuses unchanged requests and makes no alteration to the primary dataset.
- Timeline rows represent 12 four-year scenarios and 36 one-change variants. A scenario contains one worker who moves and changes job and one who retires. Each row summarises checks against a schedule supplied as input. Record counts are dependent observations. The checks test propagation of change, not the population prevalence of those transitions.
- Responses are frozen in responses.json.gz. The replay uses the recorded versions of GPT-5.4 mini (2026-03-17) and GPT-4.1 mini (2025-04-14). Several development attempts and an interrupted local annual run are excluded. The initial monthly prompt was corrected before the main P run to avoid requesting the same January booking again in later months. The roster was retained. Graph processing was serialised after a parser error, with identical completed calls replayed.

## What the results support

S produced matching visits for 457/457 in-person meetings and P for 249/273. With new profiles those figures were 216/216 and 110/134. Failures were concentrated in a small number of histories. Both planners preserved the two anchored answers in every case. The controls show some text errors can be fixed. In the main sample, the second model preferred 16 revisions and 27 originals among 45 changes. In replication it preferred 28 revisions and 21 originals among 53 changes. One profile accounts for 22 of those 28 favourable judgments. No aggregate advantage in realism follows. The four-year experiment observed all 216 specified changes with no unintended changes among 7,659 other comparisons.
