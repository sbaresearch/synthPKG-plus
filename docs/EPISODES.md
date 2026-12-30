# Generating a personal history around scheduled activities

This opt-in research module takes a single synthetic SynthPKG+ dataset and a short inclusive date range. It leaves the original rule-based generator and its scheduling options unchanged. It can run from a source checkout with the usual SynthPKG+ dependencies.

1. Read the occupation, long-term goals, stated preferences and obligations from the fictional profile. For dated shared events with an end time, supply the existing title, mode, category and participant roles with stable contact codes. Both input and outputs must be synthetic. This is not an anonymisation tool.
2. Plan concrete pursuits with responsibilities and practical limits. Assign each existing activity one primary plan, a purpose and an outcome. The accepted plan is separate from the initial profile. The activity dates and attendees cannot be chosen by the model.
3. Produce a calendar note for each selected event, rewrite existing participant follow-ups and add at most one preparation email and one working note per multi-event pursuit. A preparation uses the first eligible event without an existing in-window email where the previous day is inside the window. Working notes concern work or education. The generator alone sets IDs, dates, links and roles. It discards suggestions for extra fields. Private plans are stored as actions, goals and outcomes. Observable email and document records refer to their event via schema:about. Work and study records also use shared project identifiers. Derivations are kept in the annotation graph.
4. Optionally retrieve the resulting records by SPARQL and propose text-only changes. The critic cannot edit dates or links. A second model compares randomly ordered alternatives without seeing the private plan or proposed rationale. Missing or tied verdicts do not pass the normal filter. The optional date-priority policy tests a deliberately narrow, post hoc exception for removing an incompatible relative day phrase. Protection of meaning is imperfect. Review the proposed changes before using them in a benchmark.

The example below replays a cached result. Run from the repository root.

    python -m privpkg.episodes baseline/S1/dataset.nq --start 2026-03-01 --end 2026-03-28 --cache cache/S1 --output my-run --refine grounded --seed 5201

Other modes are none, unassisted and date-priority. The default is none. For new, paid requests, set OPENAI_API_KEY and add --live. Live mode sends fictional event details, selected profile attributes, plans or texts to OpenAI, depending on the stage. It never silently substitutes a template. The cache includes prompts and model responses, so keep it out of the system being evaluated. Use a new output directory. Model replay is deterministic given the cache. Fresh API calls are not guaranteed to match.

The module processes one bounded window at a time. Multiple existing emails for one event, incompatible participants or non-empty calendar descriptions are rejected to prevent silent overwrites. It does not simulate the effects of adding new appointments or rescheduling on the rest of the year. Run SHACL and query comparisons separately after generation.
