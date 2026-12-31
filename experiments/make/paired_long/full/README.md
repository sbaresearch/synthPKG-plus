# Development run | Longitudinal generation and cross-domain refinement

> Development run, not the PKG-6×4 run reported in the paper (the paper's run: 89 of 99 decisions, 1,117 requests). Kept for transparency.

These study files describe six fictional individuals in Austria, France and Germany from January 2024 through December 2026. Each person has two histories, one planned by rules and one with LLM assistance. Each history has two RDF exports, before and after refinement. This gives 24 N-Quads files. Each file contains four named graphs. Controls and intermediate graphs in the reproduction archive are separate from the 24 study files.

## What was held constant

Both methods use the same starting profiles, input seeds, employers, moves and employment transitions. The study configuration is in experiments/make/config/longitudinal.yaml. We verified the profile inputs against the earlier run and reproduced the native rule histories, including their two controls, byte for byte. The text writer can use an LLM for both methods. We reused 161 previously stored responses to identical requests in the rule arm. A new live request with the same seed is not guaranteed to return the same text.

## What the models did

* GPT-5.4 mini proposed phase-specific routines, travel, sickness absences, spending, communication topics and activity schedules in the LLM arm. The SynthPKG generators supplied dependent records including travel bookings, workplace visits, payments and health records. The method retains fixed profile facts. The model does not author every triple. The 27 accepted trips and 15 sickness absences in the LLM arm were checked against their exported dates. One proposed work absence before employment and one out-of-hours routine were excluded. The initial narrative review precedes the unrefined graph.
* GPT-5.4 mini drafted and reviewed messages. Claude Opus 5.6 assessed changed messages. For activities, Claude reviewed calendar patterns and contact continuity. GPT-5.4 mini identified additional concerns involving personal routines, communication, retail, travel and transitions. Claude selected changes, then checked them in a separate request. The system proposed free times and protected fixed or dependent records. Models chose whether to move a call, change an optional routine or companion, add a relevant activity at home, change a retailer or move a local purchase. No purchase date or optional guest change passed all checks. The edit log includes vetoes.
* GPT-6.3 Astra compared the alternatives for each applied cross-domain decision in both orders without version labels or the explanation from the editor. Its context included the relevant circumstances and record details. Judgments reflect model preferences. They do not measure real behaviour. The separate calendar assessment covers scheduling and relationship changes before the additional cross-domain edits. Neither assessment is a human review of the complete final graph.
* The run used 813 newly metered requests, including evaluation, for an estimated USD 8.53 at the study rates. The cost excludes cached responses. The usage ledger includes all calls incurred in this run.

## Interpreting the tables

* history.csv has one row per person and planning method. The before, after, equal, uncertain and disagreement columns are cross-domain preferences. The time column counts calls moved, date counts purchase date changes. A group decision may affect several records. The 237 applied cross-domain decisions exclude edits counted in messages.csv and calendars.csv.
* overlaps.csv has one row per original call overlapping a timed event. Call duration is rounded up to minutes. Events tagged as commutes are excluded. Both methods have 4,423 calls. The overlap count fell from 257 to 164 with rule planning and from 354 to 254 with LLM planning. All twelve histories improved on this measure. An overlap need not be an error. Classifying activities as personal, work or education uses the calendar category, with other events grouped separately. The same fictional event may appear in both methods.
* cross-domain-edits.csv records all 344 proposed decisions, the inputs, verification, actual before and after values, target identifiers and judgment. The applied rows include 193 call changes, 24 new home activities with linked visits, 17 retailer changes and three decisions affecting repeated routines. The judge preferred 189 call changes and 19 of the other 44 changes in both presentation orders. For the other changes it often considered the two alternatives equally plausible. Neither a different retailer nor an added activity establishes a factual correction.
* messages.csv contains only the 207 revised invitations and follow-ups from 1,411 reviewed messages. The judge preferred 29 and identified 12 changes from conflicting to consistent. A disagreement is recorded when the two orders give different assessments. The reproduction archive includes full decisions for unchanged messages. calendars.csv reports separate activity and continuity decisions. controls.csv contains the 60 identical comparison pairs.
* transitions.csv compares each history with its control over the same dates, first with neither change versus the first change alone, then the first change alone versus both changes. These comparisons concern generation. They are separate from the before/after refinement comparison.
* graphs.csv contains N-Quads sizes, named-graph counts, SHA-256 checksums and SHACL violations. Structural conformance does not establish plausibility. The count of events matching planned titles is descriptive. totals.json and usage.csv give aggregate results and newly metered calls.
* All results are descriptive. There are six distinct people. Linked records, repeated events, the two planning methods and multiple revisions for one person are dependent observations.

## Reproducing the results offline

Extract the reproduction archive into a working directory. Use Python 3.14 and the packages in experiments/make/requirements.txt. Run from the directory containing synthpkg and experiments/make. Keep the archived output separate from your working copy. These commands do not enable paid requests.

    export PYTHONPATH="$PWD:$PWD/experiments/make"
    export SYNTHPKG_NO_DOTENV=1 SYNTHPKG_ALLOW_NO_OSM=1
    export LONG_BATCH_DIR="$PWD/runs/pkg6-full"
    export LONG_REFERENCE="$LONG_BATCH_DIR"
    python3 -m paired_long.full.report replay
    python3 -m pytest -q experiments/make/paired_long/full/test_full.py experiments/make/paired_long/expanded/test_expanded.py experiments/make/test_paired_long.py experiments/make/test_longitudinal_config.py

For a replay of generation and refinement with the recorded model outputs, use a disposable working copy. The earlier baseline environments provide a check on persona identity. The stored responses include matched results from the earlier rule run. No separate cache import is needed.

    python3 -m paired_long.batch --cases 1 2 3 4 5 6 --workers 2 --stages input native
    for stage in story prepare plan render communication behaviour export evaluation assess domain apply judge
    do
        python3 -m paired_long.full.run "$stage" --workers 2 || exit 1
    done
    python3 -m paired_long.full.report replay

The default mode refuses a missing response. Use the archived graphs for exact comparisons. Aggregate analyses use records and model outputs, without accessing private data from real people.
