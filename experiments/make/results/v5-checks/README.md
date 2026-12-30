# Checks of the updated generator

Use the schedule-v5 and matched-v5 commands of make-study/study.py for new studies. The previous protocols remain available. Native rule-based generation uses calendar.explicit_series to emit schema:superEvent links to schema:EventSeries nodes. The new planner enables the option, gives each configured entry a local identifier and requires the prompted planner to identify a known series or mark an appointment ad hoc. The identifier follows each record through writing, checking and revision. Separate entries with the same title remain distinguishable. A new template configuration can supply explicit identifiers to keep identities stable when reordering entries.

## Separate post hoc checks

1. Replaying the same 799 writer messages and holding the old title matching policy fixed preserved all 46 correct date and time ranges, compared with zero previously. In 45 cases the writer text was retained directly. In one case the draft subject was restored after the message type check and the verified interval was preserved. The six remaining ambiguous cases still triggered fallback. Correctly identifiable start times increased from 253 to 288. A correct start alone is weaker evidence than a complete interval.
2. The two unusable calendar titles left after the earlier safeguards were replaced by the corresponding scheduled topics. Separately, applying the new final checks to the same 41 original critic candidates retained 25 instead of 27 edits. Both newly blocked changes had overwritten informative topics with slashes. The old model proposals were held fixed. No new critic was run against changed inputs.
3. Rebuilding the twelve rule-based schedules with the same inputs and seeds yielded 209 series links, including 165 weekly occurrences. Every weekly result survived a title change. Of the 172 meetings previously recognised by title, the seven flagged occurrences were all one-off lectures, each carrying a title containing Lecture. The correspondence check uses event ID, date, both times, title and place at proposal time. In the new run the grouping of participants also changes three meeting contacts in one French student history. The old prompted outputs contain no series identifiers. Their old counts cannot support a comparison against the new ID-based S counts. The new prompted format was exercised with a scripted response. No fresh model call was made.

Across the separate 120-person travel run, all 13,809 recurring calendar events were linked to one of 380 series. This is a structural check only.

## Reproduction

The original source versions of the fourteen changed frozen modules are in make-study/v4-sources.json.gz. The replay launcher reconstructs them in a temporary directory, validates the frozen source hashes and reruns the original workflow from saved model responses. The ordinary confirmation.verify function still checks the exact source tree it is run against and must reject modified code. Use frozen_v4.py to verify an archived input folder from this version of the repository.

~~~sh
export PYTHONPATH=synthpkg:make-study
export SYNTHPKG_NO_DOTENV=1
python make-study/replay_confirmation.py runs/old-study-replay
python make-study/frozen_v4.py runs/old-study-replay --verify
python make-study/check_v5.py runs/old-study-replay runs/v5-checks
python -m pytest -q make-study
~~~
