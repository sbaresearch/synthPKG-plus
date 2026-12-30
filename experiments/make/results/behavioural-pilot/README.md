# Behavioural refinement on six development histories

The pilot uses the first three templates in the matched development study, paired in order with Germany, Austria and France. Each persona has one rule-planned (S) and one prompted (P) history from January to March 2026. All six start from the retained records after structural correction and message refinement. We kept the original histories and the independent confirmation set unchanged. The two versions of the behavioural pass below share the same inputs. This is exploratory development on previously inspected data.

## Method and results

- [Open responses](open.csv). The critic received the linked records, profile and activity summaries. The model confused some IDs, proposed unchanged contacts and provided an invalid time format. No change survived.
- [Constrained choices](choices.csv). The same GPT-5.4 mini model saw roles and weekdays alongside grouped activities, used low reasoning effort and chose among existing alternatives or KEEP. The editor could change the contact for an entire group, or the physical venue or start time of a flexible individual meeting. The model had to reconsider proposed changes before acceptance. At most two rounds were allowed. The code applies changes to dependent records and checks feasibility, SHACL, existing evidence and consistency. The interface and reasoning changes were introduced together after the first run. Their individual effects are unknown.
- The archived calendars lack reliable series IDs. Repeated groups require an unambiguous match on the configured title, duration, weekday or day of month, and time, plus a shared contact. These matches are working assumptions. There were no automatic edits to a recurring group's schedule.
- Five decisions changed six of 207 meetings, five invitation senders and one linked visit. [All 12 changed records](records.csv) are listed. No appointments were added or deleted. All 12 pre-existing behavioural flags remained, with no new flags, lost checks, SHACL findings or changes to the two reference answers and their supporting links per history. These are preservation checks and cannot establish greater realism.
- GPT-4.1 mini judged calendar plausibility from the profile and activity chronologies in both orders, without planner or version labels. No changed history or individual change received an order-stable preference when the judge saw the full timelines side by side. Three histories were unchanged. All six identical controls were ties.
- In a [post hoc diagnostic](diagnostic.csv) the same judge saw the differing activities side by side and the rest of the context once. It preferred the revised laboratory staff meetings and later clinical discussion, the original student meeting, and gave inconsistent answers for the two German changes. All five identical controls were ties. A preference is not a verified correction. No human ratings were collected.
- [Usage](usage.json) records the API usage per run, with an estimated total of USD 0.224 under the project's cost assumptions. The choices run reused the original identical controls. The reported refinement durations include graph checks and exclude the independent judge.

## Reproduce locally

Install the dependencies from `experiments/make/requirements.txt` and run the following command at the repository root with a new output directory.

```sh
python experiments/make/replay_behavioural.py runs/behavioural-reproduction
```

The archive contains the exact six sets of input records, configurations and cached model responses. Replay is offline. It verifies input fingerprints, request keys and 94 output files and reconstructs the RDF for each stage. The subdirectories `open` and `choices` contain the initial and revised pilot procedures. The baseline within each is `before`. Each history includes the decisions, record differences and independent comparisons. Advice from the evaluation model never enters the refinement procedure.

For another run, use `experiments/make/behavioural_pilot.py` with the directory of the existing matched histories and a separate output directory. The explicit `--choices` flag selects the constrained interface. API access requires `--live`. The diagnostic is separate in `experiments/make/behavioural_focus.py`.
