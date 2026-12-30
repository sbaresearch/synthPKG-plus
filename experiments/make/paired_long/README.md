# Paired three-year histories

Use the repository root containing privpkg/ and experiments/make/. The main dataset is supplied separately. This package provides the control histories, raw plans, response cache, configuration, audits and code used in the comparison. The first French-parent pilot is retained only for the diagnostic replay. The main six histories use the original longitudinal scenarios.

## Running offline

Install the dependencies in experiments/make/requirements.txt with Python 3.14. The working directory must contain the supplied synthpkg and experiments/make folders. The following commands use the cached responses and do not require API keys. Work on a copy if you want to preserve all the original run logs.

    export PYTHONPATH="$PWD:$PWD/experiments/make"
    export SYNTHPKG_NO_DOTENV=1 SYNTHPKG_ALLOW_NO_OSM=1
    export LONG_BATCH_DIR="$PWD/runs/long-paired-v2"
    python3 -m pytest -q experiments/make/test_paired_long.py
    python3 -m paired_long.batch --cases 3 --stages plan review finish assess daily
    python3 -m paired_long.batch --cases 1 2 4 5 6 --stages plan review finish assess daily
    python3 -m paired_long.bundle results --data-only

The shorter replay above reuses the saved native RDF and the extracted input views. To regenerate from the profiles, run the following command first. It invokes input creation, native generation, planning, projection, review, verification, assessment and the matched comparisons. Restrict cases to 3 for the development pilot. The defaults use two workers. For a fresh, paid experiment select a separate output directory and pass --live with your own provider credentials in the environment. The batch shares one conservative cost ceiling. The output of a new API run can differ even with the same profile seed.

    python3 -m paired_long.batch --cases 3 1 2 4 5 6

## What is compared

The YAML file specifies initial profiles, sampling seeds and two transitions per person. The generator samples individual facts. The same configuration is used for both methods. No employment or housing outcomes are inferred from the model's text. A matched comparison holds the observation dates fixed and changes one additional circumstance. The LLM plans continuations separately. Scheduled event counts are descriptive. No edits to fixed circumstances or economic inputs are permitted.

The native directories contain unchanged.nq, first_only.nq and history.nq. These are the schedules with neither change, the first change only and both changes, respectively, before the common LLM writer. Earlier record comparisons are computed on those graphs. The final before.nq snapshot includes the common writer's follow-ups. The after.nq snapshot includes accepted revisions. Equality of file digests is expected when no changes survive.

## Refinement and assessment

GPT-5.4 mini writes and checks linked follow-ups to work meetings. It sees records grouped by quarter. Claude Opus 5.6 separately critiques grouped activities across the three years. It receives roles, meeting purposes, mode, first and last occurrence, count, circumstances and quarterly summaries. The editor sees actual contacts and relevant messages, plus the adjacent schedule for individual events. It may keep the original, replace a participant consistently or move a single eligible virtual meeting within the day. The verifier and RDF checks limit which changes can be applied. Fixed schedules, linked journeys and explicit mentions are protected. The scripts log the critique, proposed edits, approval decisions and applied changes.

GPT-6.3 Astra receives anonymised alternatives for the groups that actually changed and shared context in both orders, with no critic reasoning. The model assesses which set of participants and times best fits the history. It does not inspect every triple or judge every occurrence independently. Claude assesses edited messages in both orders when there are text edits. No model judge feeds back to the editor.

## Development and audit trail

The archive retains a development pass for the French parent that exposed a missing limit on optional appointments. The final pass applies configured limits to additional LLM appointments. The original parent pilot also enabled a separate diagnostic replay using the stronger critic. Its findings are outside the paired comparison. Run that check with the following commands.

    . experiments/make/paired_long/env.sh 3
    python3 -m paired_long.replay

A client visit in the German traveller case exposed a travel classification problem. The original audit is in development/client-visits. The final projection uses exactly the same activity plan, preserving visits while separating business travel from travel to the employer. A message edit in the German healthcare case exposed an internal identifier in place of a name. The initial result, judgments and diff are in development/healthcare. A subsequent output check retained the original name. That post hoc safeguard is a development correction and should not be counted as an independently demonstrated improvement. No cases were excluded.

Each spending ledger records the cached provider responses by request hash. Estimates include development and diagnostic work within the batch. The timing logs cover completed batch stages, with retries where relevant. The French development case was run in stages and has incomplete wall-clock timing. The checksums and named graph sizes for released snapshots are in the main manifest. Every graph is synthetic. Preserve graph separation if you use the data for evaluation.
